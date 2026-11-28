import numpy as np
from PIL import Image
import arabic_reshaper
from bidi.algorithm import get_display
import threading

_ocr_lock = threading.Lock()


class DualOCR:
    def __init__(self):
        from paddleocr import PaddleOCR
        # Disable secondary OCR engine to double the speed
        self.ocr_en = PaddleOCR(use_angle_cls=True, lang='en', enable_mkldnn=False)
        self.ocr_ur = None

    def extract(self, image_path: str) -> dict:
        with _ocr_lock:
            from PIL import ImageEnhance
            
            img = Image.open(image_path).convert('RGB')
        
        # 1. SPEED UP: Resize massive smartphone photos to max 1500px
        # This speeds up OCR processing by 3x - 5x on large images
        max_size = 1500
        if max(img.size) > max_size:
            ratio = max_size / max(img.size)
            img = img.resize((int(img.size[0] * ratio), int(img.size[1] * ratio)), Image.Resampling.LANCZOS)
            
        # 2. ACCURACY: Boost contrast by 30% to make faded receipt ink easier to read
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.3)
        
        img_array = np.array(img)

        en_res = self.ocr_en.ocr(img_array)
        en_lines = self._parse(en_res, 'en')
        ur_lines = []

        # Sort combined detections by (row, then left-to-right column)
        all_raw = sorted(en_lines + ur_lines, key=lambda x: (x['y_pos'], x.get('x_pos', 0)))

        # Merge cells in the same row into one combined line string.
        # This correctly handles table documents where label and amounts
        # appear as separate OCR detections on the same y-band.
        all_lines = self._merge_rows(all_raw)

        avg_conf = sum(line['confidence'] for line in all_lines) / len(all_lines) if all_lines else 0.0

        return {
            'english_lines': en_lines,
            'urdu_lines': ur_lines,
            'all_lines': all_lines,
            'raw_text': '\n'.join(line['text'] for line in all_lines),
            'confidence': round(float(avg_conf), 3),
            'debug': str(en_res)[:2000], # Don't truncate so much!
        }

    def _parse(self, result, script: str) -> list:
        lines = []
        if not result or not result[0]:
            return lines

        # Handle new PaddleOCR/PaddleX dictionary return format
        if isinstance(result[0], dict):
            for res_dict in result:
                texts = res_dict.get('rec_text', res_dict.get('rec_texts', res_dict.get('text', [])))
                scores = res_dict.get('rec_score', res_dict.get('rec_scores', res_dict.get('scores', [])))
                polys = res_dict.get('dt_polys', res_dict.get('dt_boxes', res_dict.get('boxes', [])))

                # If it's a single string instead of a list (rare edge case), wrap it
                if isinstance(texts, str):
                    texts = [texts]
                    scores = [scores] if not isinstance(scores, list) else scores
                    polys = [polys] if not isinstance(polys, list) else polys

                if not isinstance(scores, list) or len(scores) < len(texts):
                    scores = scores + [1.0] * (len(texts) - len(scores)) if isinstance(scores, list) else [1.0] * len(texts)
                if not isinstance(polys, list) or len(polys) < len(texts):
                    polys = polys + [[[0,0],[0,0],[0,0],[0,0]]] * (len(texts) - len(polys)) if isinstance(polys, list) else [[[0,0],[0,0],[0,0],[0,0]]] * len(texts)

                for i in range(len(texts)):
                    try:
                        bbox = polys[i]
                        text = str(texts[i])
                        conf = scores[i]
                        
                        if isinstance(bbox, np.ndarray):
                            bbox = bbox.tolist()

                        if not isinstance(bbox, (list, tuple)) or len(bbox) == 0 or not isinstance(bbox[0], (list, tuple)) or len(bbox[0]) < 2:
                            bbox = [[0, 0], [0, 0], [0, 0], [0, 0]]

                        try:
                            conf_float = round(float(conf), 3)
                        except (ValueError, TypeError):
                            conf_float = 1.0

                        if script == 'ur':
                            try:
                                text = get_display(arabic_reshaper.reshape(text))
                            except Exception:
                                pass

                        lines.append({
                            'text': text.strip(),
                            'confidence': conf_float,
                            'y_pos': int(bbox[0][1]),
                            'x_pos': int(bbox[0][0]),
                            'script': script,
                            'bbox': bbox,
                        })
                    except Exception:
                        continue
            return lines

        # Handle older PaddleOCR list-of-lists format
        for item in result[0]:
            try:
                bbox = [[0, 0], [0, 0], [0, 0], [0, 0]]
                text = ""
                conf = 1.0

                if isinstance(item, (list, tuple)):
                    if len(item) == 2:
                        if isinstance(item[0], (list, tuple)):
                            bbox = item[0]
                        else:
                            text = str(item[0])
                        
                        if isinstance(item[1], (list, tuple)):
                            text = str(item[1][0])
                            if len(item[1]) > 1:
                                conf = item[1][1]
                        else:
                            if not text:
                                text = str(item[1])
                            else:
                                conf = item[1]
                    elif len(item) >= 3:
                        if isinstance(item[0], (list, tuple)):
                            bbox = item[0]
                        text = str(item[1])
                        conf = item[2]
                else:
                    continue

                if not isinstance(bbox, (list, tuple)) or len(bbox) == 0 or not isinstance(bbox[0], (list, tuple)) or len(bbox[0]) < 2:
                    bbox = [[0, 0], [0, 0], [0, 0], [0, 0]]

                try:
                    conf_float = round(float(conf), 3)
                except (ValueError, TypeError):
                    conf_float = 1.0

                if script == 'ur':
                    try:
                        text = get_display(arabic_reshaper.reshape(text))
                    except Exception:
                        pass

                lines.append({
                    'text': text.strip(),
                    'confidence': conf_float,
                    'y_pos': int(bbox[0][1]),
                    'x_pos': int(bbox[0][0]),
                    'script': script,
                    'bbox': bbox,
                })
            except Exception:
                continue
        return lines

    def _merge_rows(self, lines: list, y_thr: int = 18, x_thr: int = 80) -> list:
        """
        Groups OCR detections that share the same row (within y_thr pixels)
        and merges them into a single combined-text line, ordered left-to-right
        by x_pos.

        Why this matters
        ----------------
        For table / ledger documents each row has multiple cells:
            "Rent Income"   "$2,000"   "$1,050"   "$5,150"
        These land at the same y-position.  The old _dedup kept only ONE cell
        per band, throwing away the amounts.  _merge_rows keeps all of them
        and joins them into:
            "Rent Income $2,000 $1,050 $5,150"
        so the direct line-item extractor can pick the last (total-column)
        amount correctly.

        For normal line-by-line receipts each logical line is already a single
        detection, so merging has no effect.
        """
        if not lines:
            return []

        # --- 1. Group by y-band -------------------------------------------
        groups: list[list] = [[lines[0]]]
        for line in lines[1:]:
            # Compare against the first item of the current group (stable ref)
            if abs(line['y_pos'] - groups[-1][0]['y_pos']) <= y_thr:
                groups[-1].append(line)
            else:
                groups.append([line])

        # --- 2. Within each group: dedup same-position en/ur copies, then merge ---
        merged: list = []
        for group in groups:
            # Sort left → right
            group.sort(key=lambda l: l.get('x_pos', 0))

            # For each x-column slot keep only the HIGHEST-CONFIDENCE detection.
            # This removes garbled Arabic-OCR readings of English text that land
            # at the same bbox position but with lower confidence.
            deduped: list = []
            for item in group:
                placed = False
                for i, prev in enumerate(deduped):
                    if abs(item.get('x_pos', 0) - prev.get('x_pos', 0)) <= x_thr:
                        if item['confidence'] > prev['confidence']:
                            deduped[i] = item
                        placed = True
                        break
                if not placed:
                    deduped.append(item)

            deduped.sort(key=lambda l: l.get('x_pos', 0))

            # Join all surviving cell texts for this row
            row_text = ' '.join(d['text'] for d in deduped if d['text'].strip())
            avg_conf = sum(d['confidence'] for d in deduped) / len(deduped)

            merged.append({
                'text': row_text,
                'confidence': round(avg_conf, 3),
                'y_pos': deduped[0]['y_pos'],
                'x_pos': deduped[0].get('x_pos', 0),
                'script': deduped[0]['script'],
                'bbox': deduped[0]['bbox'],
            })

        return merged


_OCR_INSTANCE = None


def get_ocr() -> DualOCR:
    global _OCR_INSTANCE
    if _OCR_INSTANCE is None:
        _OCR_INSTANCE = DualOCR()
    return _OCR_INSTANCE
