import gradio as gr

from ui.theme import get_modern_theme, MODERN_CSS
from working.config import DEFAULT_ANNUAL_INCOME, TAX_YEAR
from working.handlers import (
    chat_fn, delete_history_entry, get_initial_dropdown_choices,
    process_images, quick_tax, view_history,
)

HELP_MARKDOWN = """
<div class="info-card" style="margin-bottom: 1.5rem;">
  <h3 style="margin-top:0;">How to Use TaxMate AI</h3>
  <p style="color: #64748b; margin-bottom: 2rem;">Learn how to make the most of TaxMate AI.</p>

  <div style="margin-bottom: 1.5rem;">
      <strong style="color: #0f172a; display: block; margin-bottom: 0.25rem;">1. Upload Receipts</strong>
      <p style="font-size: 0.875rem; margin: 0;">Go to the Dashboard. Upload your receipt photos (JPG/PNG). Enter your annual salary to map FBR slabs, then click Analyze.</p>
  </div>

  <div style="margin-bottom: 1.5rem;">
      <strong style="color: #0f172a; display: block; margin-bottom: 0.25rem;">2. Review Results</strong>
      <p style="font-size: 0.875rem; margin: 0;">See spending categories, extracted text, and potential tax savings immediately on your screen.</p>
  </div>

  <div style="margin-bottom: 1.5rem;">
      <strong style="color: #0f172a; display: block; margin-bottom: 0.25rem;">3. Track History</strong>
      <p style="font-size: 0.875rem; margin: 0;">Switch to the Expense History tab. Select a month, year, or individual receipt to see your spending trends and conclusions.</p>
  </div>

  <div style="margin-bottom: 1.5rem;">
      <strong style="color: #0f172a; display: block; margin-bottom: 0.25rem;">4. Chat with the AI</strong>
      <p style="font-size: 0.875rem; margin: 0;">Ask questions about your spending in English or Urdu context-freely.</p>
  </div>
</div>

<div class="info-card" style="display: flex; flex-direction: column; justify-content: center;">
  <div style="width: 3rem; height: 3rem; background: #ffffff; border-radius: 9999px; display: flex; align-items: center; justify-content: center; font-size: 1.5rem; margin-bottom: 1rem; border: 1px solid #f1f5f9; box-shadow: 0 1px 2px 0 rgba(0,0,0,0.05);">&#128274;</div>
  <h4 style="color: #0f172a; margin-top: 0; margin-bottom: 0.5rem; font-size: 1.125rem;">Privacy First Architecture</h4>
  <p style="font-size: 0.875rem; margin: 0; line-height: 1.6;">All extraction runs fully locally using PaddleOCR. Everything is processed entirely in-memory — no data is logged or sent anywhere except the Groq API when you explicitly ask conversational questions.</p>
</div>
"""


def create_demo() -> gr.Blocks:
    initial_choices = get_initial_dropdown_choices()

    with gr.Blocks(theme=get_modern_theme(), css=MODERN_CSS, title='TaxMate AI') as demo:
        user_state = gr.State({'tax_result': {}, 'deductibles': {}})

        # ── Header ──────────────────────────────────────────────────────────
        gr.HTML("""
        <div class="website-header">
            <div class="header-content">
                <div class="brand">
                    <div class="brand-logo">T</div>
                    <span class="brand-name">TaxMate AI</span>
                </div>
            </div>
        </div>
        """)

        with gr.Tabs(elem_classes="tabs"):

            # ── DASHBOARD ────────────────────────────────────────────────────
            with gr.TabItem('Dashboard'):
                gr.Markdown(
                    "## Dashboard & Receipts\n"
                    "<p style='color:#64748b; margin-top:0.5rem;'>Upload receipts to extract spending categories and estimate your tax liability.</p>"
                )

                with gr.Row():
                    # Left: inputs
                    with gr.Column(scale=1):
                        with gr.Group(elem_classes="info-card"):
                            gr.Markdown("**1. Upload & Configure**")
                            annual_income = gr.Number(
                                label='Annual Salary (PKR)',
                                value=DEFAULT_ANNUAL_INCOME,
                                precision=0,
                                info="Used to map FBR tax slabs",
                            )
                            receipt_images = gr.File(
                                label='Upload Receipts (JPG / PNG)',
                                file_count='multiple',
                                file_types=['image'],
                                elem_classes="gr-file",
                                type="filepath",
                            )
                            analyze_btn = gr.Button('Analyze Receipts', variant='primary', size="lg")
                            dash_clear_btn = gr.Button('Clear Results', size="sm")

                    # Right: summary output
                    with gr.Column(scale=2):
                        summary_text = gr.Textbox(
                            label='Report & Insights',
                            lines=12,
                            interactive=False,
                            elem_classes="info-card",
                        )

                # Bottom: chart + table
                with gr.Row():
                    with gr.Column(scale=1):
                        chart_img = gr.Image(
                            label='Spending Breakdown',
                            type='filepath',
                            elem_classes="info-card",
                        )
                    with gr.Column(scale=2):
                        receipts_table = gr.DataFrame(
                            label='Extracted Receipt Data',
                            interactive=False,
                            wrap=True,
                        )

                hidden_out = gr.Textbox(visible=False)
                # analyze_btn.click and dash_clear_btn.click are registered below

            # ── EXPENSE HISTORY ───────────────────────────────────────────────
            with gr.TabItem('Expense History'):
                gr.Markdown(
                    "## Expense History\n"
                    "<p style='color:#64748b; margin-top:0.5rem;'>Monitor your monthly and yearly spending trends. Every uploaded receipt is saved here automatically.</p>"
                )

                with gr.Row():
                    with gr.Column(scale=2):
                        history_dropdown = gr.Dropdown(
                            label='Select Period or Receipt',
                            choices=initial_choices,
                            value=initial_choices[0] if initial_choices else None,
                            interactive=True,
                            info="Choose All Time, a Year, a Month, or a specific receipt.",
                        )
                    with gr.Column(scale=1):
                        view_btn = gr.Button('View Report', variant='primary')
                        delete_btn = gr.Button('🗑️ Delete Selected Entry', variant='secondary', size='sm')
                        hist_clear_btn = gr.Button('Clear Report', size='sm')
                        delete_status = gr.Textbox(
                            show_label=False,
                            interactive=False,
                            placeholder='',
                            lines=1,
                            max_lines=1,
                        )

                # Summary + chart side by side
                with gr.Row():
                    with gr.Column(scale=1):
                        history_summary = gr.Textbox(
                            label='Summary & Conclusion',
                            lines=20,
                            interactive=False,
                            elem_classes="info-card",
                        )
                    with gr.Column(scale=2):
                        history_chart = gr.Image(
                            label='Analytics Dashboard',
                            type='filepath',
                            elem_classes="info-card",
                        )

                # Receipt log table
                history_table = gr.Textbox(
                    label='Receipt Log',
                    lines=10,
                    interactive=False,
                    elem_classes="info-card",
                )

                view_btn.click(
                    fn=view_history,
                    inputs=[history_dropdown],
                    outputs=[history_summary, history_chart, history_table],
                )

                # Also trigger on dropdown change for convenience
                history_dropdown.change(
                    fn=view_history,
                    inputs=[history_dropdown],
                    outputs=[history_summary, history_chart, history_table],
                )

                # Delete selected individual receipt entry
                delete_btn.click(
                    fn=delete_history_entry,
                    inputs=[history_dropdown],
                    outputs=[history_dropdown, history_summary, history_chart, history_table, delete_status],
                )

                # Clear report output fields only
                hist_clear_btn.click(
                    fn=lambda: ('', None, ''),
                    outputs=[history_summary, history_chart, history_table],
                )

            # Register analyze_btn + dash_clear_btn here (after history_dropdown is defined)
            analyze_btn.click(
                fn=process_images,
                inputs=[receipt_images, annual_income, user_state],
                outputs=[summary_text, chart_img, hidden_out, receipts_table, history_dropdown, user_state],
            )

            # Clear all Dashboard result fields
            dash_clear_btn.click(
                fn=lambda: ('', None, None),
                outputs=[summary_text, chart_img, receipts_table],
            )

            # ── AI ASSISTANT ──────────────────────────────────────────────────
            with gr.TabItem('AI Assistant'):
                gr.Markdown(
                    "## AI Assistant\n"
                    "<p style='color:#64748b; margin-top:0.5rem;'>Ask questions about your tax situation in English or Urdu.</p>"
                )
                with gr.Row():
                    with gr.Column():
                        chatbot = gr.Chatbot(
                            label='',
                            height=500,
                            avatar_images=(None, "https://huggingface.co/front/assets/huggingface_logo-noborder.svg"),
                            elem_classes="gr-chatbot",
                            show_label=False,
                        )
                        with gr.Row():
                            chat_input = gr.Textbox(
                                placeholder='Ask anything... e.g. Mera kitna tax banta hai?',
                                show_label=False,
                                scale=4,
                            )
                            send_btn = gr.Button('Send', variant='primary', scale=1)
                        clear_btn = gr.Button('Clear Conversation', size="sm")

                send_btn.click(fn=chat_fn, inputs=[chat_input, chatbot, user_state], outputs=[chatbot, chat_input])
                chat_input.submit(fn=chat_fn, inputs=[chat_input, chatbot, user_state], outputs=[chatbot, chat_input])
                clear_btn.click(fn=lambda: ([], ''), outputs=[chatbot, chat_input])

            # ── FBR CALCULATOR ────────────────────────────────────────────────
            with gr.TabItem('FBR Calculator'):
                gr.Markdown(
                    f"## FBR Quick Calculator (Tax Year {TAX_YEAR})\n"
                    "<p style='color:#64748b; margin-top:0.5rem;'>Instant tax liability estimate based on your salary.</p>"
                )
                with gr.Row(elem_classes="info-card"):
                    with gr.Column():
                        calc_income = gr.Number(label='Annual Salary (PKR)', value=2_400_000, precision=0)
                        calc_btn = gr.Button('Calculate Tax Liability', variant='primary')
                    with gr.Column():
                        calc_output = gr.Textbox(label='Calculation Details', lines=10, interactive=False)

                calc_btn.click(fn=quick_tax, inputs=[calc_income], outputs=[calc_output])

            # ── USER GUIDE ────────────────────────────────────────────────────
            with gr.TabItem('User Guide'):
                gr.Markdown(
                    "## User Guide\n"
                    "<p style='color:#64748b; margin-top:0.5rem;'>Learn how to make the most of TaxMate AI.</p>"
                )
                with gr.Row():
                    gr.HTML(HELP_MARKDOWN)

    return demo