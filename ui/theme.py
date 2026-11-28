import gradio as gr


def get_modern_theme():
    """Crisp, professional white-and-sky-blue SaaS theme."""
    return gr.themes.Base(
        primary_hue="sky",
        secondary_hue="blue",
        neutral_hue="slate",
        font=[gr.themes.GoogleFont("Inter"), "system-ui", "sans-serif"],
        font_mono=[gr.themes.GoogleFont("Fira Code"), "Consolas", "monospace"],
    ).set(
        # Layout
        body_background_fill="#ffffff",
        body_background_fill_dark="#ffffff",
        body_text_color="#1e293b",
        body_text_color_dark="#1e293b",
        background_fill_primary="#ffffff",
        background_fill_primary_dark="#ffffff",
        background_fill_secondary="#f8fafc",
        background_fill_secondary_dark="#f8fafc",
        
        # Block surfaces
        block_background_fill="#f8fafc",
        block_background_fill_dark="#f8fafc",
        block_border_color="#e2e8f0",
        block_border_color_dark="#e2e8f0",
        block_border_width="1px",
        block_shadow="0 1px 3px 0 rgba(0,0,0,0.08)",
        block_radius="10px",
        
        # Block Labels
        block_label_background_fill="#ffffff",
        block_label_background_fill_dark="#ffffff",
        block_label_text_color="#0f172a",
        block_label_text_color_dark="#0f172a",
        block_title_background_fill="#ffffff",
        block_title_background_fill_dark="#ffffff",
        block_title_text_color="#0f172a",
        block_title_text_color_dark="#0f172a",
        
        # Inputs
        input_background_fill="#ffffff",
        input_background_fill_dark="#ffffff",
        input_border_color="#cbd5e1",
        input_border_color_dark="#cbd5e1",
        input_border_color_focus="#0ea5e9",
        input_border_color_focus_dark="#0ea5e9",
        input_border_width="1px",
        input_radius="8px",
        
        # Primary button
        button_primary_background_fill="#0ea5e9",
        button_primary_background_fill_dark="#0ea5e9",
        button_primary_background_fill_hover="#0284c7",
        button_primary_background_fill_hover_dark="#0284c7",
        button_primary_border_color="transparent",
        button_primary_border_color_dark="transparent",
        button_primary_text_color="#ffffff",
        button_primary_text_color_dark="#ffffff",
        
        # Secondary button
        button_secondary_background_fill="#ffffff",
        button_secondary_background_fill_dark="#ffffff",
        button_secondary_background_fill_hover="#f8fafc",
        button_secondary_background_fill_hover_dark="#f8fafc",
        button_secondary_text_color="#0ea5e9",
        button_secondary_text_color_dark="#0ea5e9",
        
        # Tables
        table_border_color="#e2e8f0",
        table_border_color_dark="#e2e8f0",
        table_even_background_fill="#ffffff",
        table_even_background_fill_dark="#ffffff",
        table_odd_background_fill="#f8fafc",
        table_odd_background_fill_dark="#f8fafc",
        table_row_focus="#f1f5f9",
        table_row_focus_dark="#f1f5f9",
        
        # Borders
        border_color_primary="#e2e8f0",
        border_color_primary_dark="#e2e8f0",
        # Panel
        panel_background_fill="#ffffff",
        panel_background_fill_dark="#ffffff",
        panel_border_color="#e2e8f0",
        panel_border_color_dark="#e2e8f0",
    )


MODERN_CSS = """
/* ============================================================
   GLOBAL RESET – stop Gradio from fighting with our layout
   ============================================================ */
*, *::before, *::after {
    box-sizing: border-box;
}

html {
    scroll-behavior: smooth;
}

body, body.dark {
    background-color: #ffffff !important;
    color: #1e293b !important;
    font-family: 'Inter', system-ui, sans-serif !important;
    -webkit-font-smoothing: antialiased;
    margin: 0;
    padding: 0;
    /* Prevents the scrollbar from appearing/disappearing and causing layout shift */
    overflow-y: scroll;
}

/* ============================================================
   GRADIO CONTAINER – stable, centred, NO conflicting heights
   ============================================================ */
.gradio-container, .dark .gradio-container {
    max-width: 100% !important;
    width: 100% !important;
    margin: 0 !important;
    padding: 0 !important;
    /* DO NOT set min-height here – it fights Gradio's internal height management
       and causes the layout to constantly re-calculate → the "shaking" effect. */
    background-color: #ffffff !important;
}

/* The inner app wrapper Gradio adds */
.gradio-container > .main,
.gradio-container > .wrap {
    padding: 0 !important;
    margin: 0 !important;
}

/* ============================================================
   WEBSITE HEADER
   ============================================================ */
.website-header {
    background: #ffffff;
    border-bottom: 1px solid #e2e8f0;
    padding: 0 1.5rem;
    height: 64px;
    display: flex;
    align-items: center;
    box-shadow: 0 1px 2px 0 rgba(0, 0, 0, 0.05);
    /* Standard sticky nav that won't fight Gradio's layout engine */
    position: sticky;
    top: 0;
    z-index: 50;
}

.header-content {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: flex-start;
}

.brand {
    display: flex;
    align-items: center;
    gap: 0.5rem;
}

.brand-logo {
    width: 2rem;
    height: 2rem;
    background-color: #0ea5e9;
    color: white;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: bold;
    font-size: 1.25rem;
    border-radius: 0.5rem;
}

.brand-name {
    font-weight: 700;
    font-size: 1.25rem;
    color: #0f172a;
    letter-spacing: -0.02em;
}

/* ============================================================
   TOP NAV BAR (Tabs)
   Normal document flow to avoid shaking.
   ============================================================ */
.tabs > .tab-nav,
.dark .tabs > .tab-nav {
    display: flex !important;
    align-items: center !important;
    justify-content: flex-start !important;
    padding: 0 1.5rem !important;
    border-bottom: 1px solid #e2e8f0 !important;
    max-width: 1080px !important;
    margin: 0 auto 2rem auto !important;
    gap: 1rem !important;
}

/* Push page content below */
.tabs > .tabitem,
.tabs > .tab-content {
    padding: 1rem 0 !important;
}

/* ============================================================
   NAV BUTTONS – look like website links, not dashboard tabs
   ============================================================ */
.tabs > .tab-nav > button,
.dark .tabs > .tab-nav > button {
    /* Reset every Gradio default that makes this look like a tab widget */
    border: none !important;
    border-bottom: 2px solid transparent !important;
    border-radius: 0 !important;
    background: transparent !important;

    color: #475569 !important;
    font-size: 0.875rem !important;
    font-weight: 500 !important;
    padding: 0 1rem !important;
    height: 64px !important;             /* fill full nav height */
    line-height: 64px !important;
    margin: 0 !important;
    cursor: pointer !important;
    transition: color 0.18s ease, border-color 0.18s ease !important;
    white-space: nowrap !important;
}

.tabs > .tab-nav > button:hover,
.dark .tabs > .tab-nav > button:hover {
    color: #0f172a !important;
    background: transparent !important;
    border-bottom-color: #cbd5e1 !important;
}

/* Active nav link: underline style, NOT a filled badge */
.tabs > .tab-nav > button.selected,
.dark .tabs > .tab-nav > button.selected {
    color: #0284c7 !important;
    background: transparent !important;
    border-bottom: 2px solid #0ea5e9 !important;
    font-weight: 600 !important;
}

/* ============================================================
   PAGE CONTENT WRAPPER – constrain width like a real website
   ============================================================ */
.tabitem {
    /* Each page section gets proper centering */
    padding-left: 0 !important;
    padding-right: 0 !important;
}

/* Inject a centred content column inside each tab */
.tabitem > .gap {
    max-width: 1080px !important;
    margin: 0 auto !important;
    padding: 0 1.5rem !important;
    width: 100% !important;
}

/* ============================================================
   ANIMATIONS
   ============================================================ */
@keyframes fadeIn {
    from { opacity: 0; transform: translateY(6px); }
    to   { opacity: 1; transform: translateY(0); }
}

.tabitem {
    animation: fadeIn 0.2s ease-out both !important;
}

/* ============================================================
   CARDS / INFO PANELS
   ============================================================ */
.info-card, .dark .info-card {
    background: #f8fafc !important;
    border: 1px solid #e2e8f0 !important;
    border-radius: 10px !important;
    padding: 1.5rem !important;
    box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.05) !important;
}

/* ============================================================
   FILE UPLOAD DROPZONE
   ============================================================ */
.gr-file, .dark .gr-file {
    border: 2px dashed #cbd5e1 !important;
    background-color: #ffffff !important;
    border-radius: 10px !important;
    transition: border-color 0.25s ease !important;
    text-align: center !important;
}

.gr-file:hover, .dark .gr-file:hover {
    border-color: #0ea5e9 !important;
}

/* ============================================================
   BUTTONS
   ============================================================ */
.gr-button {
    font-weight: 500 !important;
    border-radius: 8px !important;
    transition: all 0.18s ease-in-out !important;
}

/* ============================================================
   CHATBOT
   ============================================================ */
.gr-chatbot, .dark .gr-chatbot {
    border-radius: 10px !important;
    background: #ffffff !important;
    border: 1px solid #e2e8f0 !important;
}

.user, .dark .user {
    background: #f0f9ff !important;
}

.bot, .dark .bot {
    background: #ffffff !important;
    border: 1px solid #e2e8f0 !important;
}

/* ============================================================
   TYPOGRAPHY
   ============================================================ */
h1, h2, h3, h4, h5,
.dark h1, .dark h2, .dark h3, .dark h4, .dark h5 {
    color: #0f172a !important;
    font-family: 'Inter', system-ui, sans-serif !important;
}

p, span, label,
.dark p, .dark span, .dark label {
    color: #334155 !important;
}

/* ============================================================
   HIDE GRADIO CHROME WE DON'T WANT
   ============================================================ */
footer          { display: none !important; }
.app-header     { display: none !important; }

/* Hide Gradio's own version badge */
#gradio-version { display: none !important; }

/* ============================================================
   FIX: DROPDOWN OPTIONS HOVER COLOR
   ============================================================ */
.options > .option:hover, 
.options > li:hover,
[role="option"]:hover,
.gr-select-options li:hover {
    background-color: #f1f5f9 !important;
    color: #0f172a !important;
}

/* ============================================================
   FIX: FORCE LIGHT HEADERS AND TABLES
   ============================================================ */
.label-wrap, .dark .label-wrap,
.block-title, .dark .block-title,
.gr-block > label, .dark .gr-block > label {
    background-color: transparent !important;
    color: #0f172a !important;
}

table th, .dark table th {
    background-color: #f8fafc !important;
    color: #0f172a !important;
}

table td, .dark table td {
    background-color: #ffffff !important;
    color: #1e293b !important;
}

tbody tr:hover, .dark tbody tr:hover,
table th:hover, .dark table th:hover {
    background-color: #f1f5f9 !important;
    color: #0f172a !important;
}
"""
