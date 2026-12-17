import json
import re
import pandas as pd
import gradio as gr
from backend.rag import AgriGeoRAG, wants_yield
from backend.database import counts, query_yield, yield_labels, session
from backend.map_utils import district_map_html, METRICS
from backend import voice, geo
from backend.hardware import hardware_status
from backend.query_parser import extract_query_filters
from backend.ndvi import wants_ndvi

ENGINE = None

def get_engine():
    global ENGINE
    if ENGINE is None:
        ENGINE = AgriGeoRAG()
    return ENGINE

def parse_year(text):
    m = re.search(r"(?<!\d)(\d{4})(?!\d)", str(text or ""))
    return int(m.group(1)) if m else None

def ask(q, d, c, y, lang):
    try:
        year = parse_year(y)
        if str(y or "").strip() and year is None:
            return "Year not understood: use a form like 2019 or 2019-20.", ""
        r = get_engine().answer(q, lang, (d or "").strip() or None, (c or "").strip() or None, year)
        evidence = []
        f = r.get("filters") or {}
        evidence.append(f"Filters used: district={f.get('district')}, crop={f.get('crop')}, year={f.get('year')}")
        for i, h in enumerate(r["sources"], 1):
            evidence.append(f"[{i}] {h['source']} | page {h.get('page')} | {h.get('amfu_label') or ''} | scope={h.get('evidence_scope')} | score {h['score']:.3f}\n{h['text']}")
        if r["yield_rows"]:
            evidence.append("SQL YIELD ROWS:\n" + json.dumps(r["yield_rows"], ensure_ascii=False, indent=2))
        if r.get("ndvi"):
            from backend.ndvi import ndvi_block
            evidence.append(ndvi_block(r["ndvi"]))
        evidence.append(f"Latency: {r['latency_ms']} ms")
        return r["answer"], "\n\n---\n\n".join(evidence)
    except Exception as e:
        return f"Application error: {e}", "Check terminal output and README."

def analytics(d, c):
    rows = query_yield((d or "").strip() or None, (c or "").strip() or None, limit=1000)
    cols = ["state", "district", "district_canonical", "crop", "year_label", "season", "area", "production", "yield_value", "yield_unit", "source_file", "source_row"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    note = f"{len(rows)} structured record(s). Units are preserved as recorded."
    if not rows:
        note += " Nothing matched: check district spelling or load data with python ingest.py."
    return df, note

def trend_plot(d):
    import plotly.express as px
    rows = query_yield((d or "").strip() or None, None, limit=1000)
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df["label"] = df["district_canonical"].fillna(df["district"])
    return px.line(df.sort_values("year"), x="year_label", y="yield_value", color="label", markers=True,
                   labels={"yield_value": "Yield (t/ha), all crops", "year_label": "Agricultural year", "label": "District"})

def ndvi_plot(d):
    import plotly.express as px
    canon = geo.canonical_district((d or "").strip()) if (d or "").strip() else None
    with session() as c:
        if canon:
            df = pd.read_sql("SELECT obs_date, ndvi FROM ndvi_records WHERE district_canonical=? ORDER BY obs_date", c, params=(canon,))
            title = f"NDVI observations (source provenance unverified), {canon}"
        else:
            df = pd.read_sql("SELECT obs_date, AVG(ndvi) ndvi FROM ndvi_records GROUP BY obs_date ORDER BY obs_date", c)
            title = "NDVI observations (source provenance unverified), mean of available districts"
    if df.empty:
        return None
    return px.line(df, x="obs_date", y="ndvi", title=title, labels={"obs_date": "Date", "ndvi": "NDVI (vegetation-index observation)"})

def voice_ask(transcript, d, c, lang, speak_answer):
    transcript = re.sub(r"\s+", " ", str(transcript or "")).strip()
    if not transcript:
        return "", "", None, "No transcript received. Use Start microphone and speak, or type your question."
    answer_lang = voice.detect_script_language(transcript) if lang == "Auto" else lang
    try:
        result = get_engine().answer(transcript, answer_lang, (d or "").strip() or None, (c or "").strip() or None, None)
        text = result.get("answer", "")
    except Exception as e:
        return transcript, f"Voice answer failed: {e}", None, f"Heard: {transcript}"
    status = "Browser transcript received | Answer generated with the existing RAG provider."
    audio_out = None
    is_provider_error = str(text).startswith(("LLM providers unavailable:", "No LLM provider could generate an answer."))
    if speak_answer and text and not is_provider_error:
        try:
            audio_out = voice.speak(text, answer_lang)
        except voice.VoiceError as e:
            status += f" | Voice playback unavailable: {e}"
    elif is_provider_error:
        status += " | Spoken playback skipped because no LLM answer was generated."
    return transcript, text, audio_out, status

def kb():
    y, n = counts()
    from backend.database import ndvi_count
    nd = ndvi_count()
    yield_note = ("Loaded structured yield records. Check source coverage and units before interpretation."
                  if y else "No yield records are loaded. Add a permitted APY CSV to data/raw/yield/ and run python ingest.py.")
    advisory_note = ("Advisory passages are indexed. Check publication dates before using recommendations."
                     if n else "No advisory PDFs are indexed. Add a permitted advisory PDF to data/raw/advisories/ and run python ingest.py.")
    ndvi_note = ("NDVI observations are loaded; document the data provenance."
                 if nd else "No NDVI observations are loaded. Add a permitted, provenance-documented NDVI CSV to data/raw/ndvi/ and run python ingest.py.")
    return (f"SQLite yield records: {y}\\nAdvisory chunks: {n}\\nNDVI observations: {nd}\\n\\n"
            + yield_note + "\\n" + advisory_note + "\\n" + ndvi_note)

def _query_year_bounds(question):
    years = [int(x) for x in re.findall(r"(?<!\d)(20\d{2})(?!\d)", str(question or ""))]
    return (min(years), max(years)) if years else (None, None)

def _yield_evidence(question, district, crop):
    start_year, end_year = _query_year_bounds(question)
    rows = query_yield(district, crop, limit=1000)
    if start_year is not None:
        rows = [r for r in rows if start_year <= int(r["year"]) <= end_year]
    aggregate_fallback = False
    if not rows and crop:
        rows = query_yield(district, None, limit=1000)
        if start_year is not None:
            rows = [r for r in rows if start_year <= int(r["year"]) <= end_year]
        aggregate_fallback = bool(rows)
    rows.sort(key=lambda r: (int(r["year"]), str(r["district"])))
    if not rows:
        return ("SOURCE ROUTE: STRUCTURED YIELD DATABASE\n"
                f"Filters: district={district or 'all'}, crop={crop or 'all'}, years={start_year or 'all'}–{end_year or 'all'}\n"
                "No matching yield records were found. Check filters and run python ingest.py if the database is not populated.")
    lines = ["SOURCE ROUTE: STRUCTURED YIELD DATABASE",
             f"Filters: district={district or 'all'}, crop={crop or 'all'}, years={start_year or 'all'}–{end_year or 'all'}",
             f"Matched {len(rows)} record(s). Values and units below are taken directly from SQLite."]
    if aggregate_fallback:
        lines.append(f"IMPORTANT: No crop-specific yield records exist for '{crop}'. The records below are ALL-CROPS aggregates and must not be interpreted as {crop}-specific yield.")
    for i, r in enumerate(rows[:100], 1):
        lines.append(f"#{i} district={r['district']} (canonical={r.get('district_canonical')}); crop={r['crop']}; year={r.get('year_label') or r['year']}; yield={r['yield_value']} {r['yield_unit']}; area={r.get('area')} ha; production={r.get('production')} tonnes; source={r['source_file']} row={r['source_row']}")
    if len(rows) > 100:
        lines.append(f"Showing first 100 of {len(rows)} matching records.")
    return "\n\n".join(lines)

def _ndvi_evidence(question, district):
    start_year, end_year = _query_year_bounds(question)
    clauses, args = [], []
    if district:
        clauses.append("district_canonical = ?")
        args.append(geo.canonical_district(district) or district)
    if start_year is not None:
        clauses.append("year BETWEEN ? AND ?")
        args.extend([start_year, end_year])
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as conn:
        total = conn.execute("SELECT COUNT(*) FROM ndvi_records" + where, args).fetchone()[0]
        rows = conn.execute("SELECT district,district_canonical,obs_date,year,month,ndvi,product,source,source_file,source_row FROM ndvi_records" + where + " ORDER BY obs_date LIMIT 100", args).fetchall()
    if not total:
        return "SOURCE ROUTE: STRUCTURED NDVI DATABASE\nNo matching NDVI observations were found. Check district/year filters and verify that the NDVI CSV was ingested."
    lines = ["SOURCE ROUTE: STRUCTURED NDVI DATABASE",
             f"Filters: district={district or 'all'}, years={start_year or 'all'}–{end_year or 'all'}",
             f"Matched {total} observation(s); displaying {len(rows)}. NDVI is vegetation-index information, not yield and not crop-specific; source provenance is unverified."]
    for i, r in enumerate(rows, 1):
        lines.append(f"#{i} district={r['district']} (canonical={r['district_canonical']}); date={r['obs_date']}; NDVI={r['ndvi']}; product={r['product'] or 'not recorded'}; source={r['source'] or r['source_file']} row={r['source_row']}")
    return "\n\n".join(lines)

def evidence(q, d, c):
    if not (q or "").strip():
        return "Type a search query."
    try:
        district, crop, _year = extract_query_filters(q, (d or "").strip() or None, (c or "").strip() or None)
        if wants_yield(q):
            return _yield_evidence(q, district, crop)
        if wants_ndvi(q):
            return _ndvi_evidence(q, district)
        hits = get_engine().retriever.search(q, district, crop, k=10)
        if not hits:
            return (f"SOURCE ROUTE: ADVISORY PDF SEARCH\nFilters: district={district or 'all'}, crop={crop or 'all'}\n"
                    "No matching advisory passages were found. Check filters or ingest the relevant permitted official PDF.")
        lines = ["SOURCE ROUTE: ADVISORY PDF HYBRID SEARCH",
                 f"Filters inferred/applied: district={district or 'all'}, crop={crop or 'all'}"]
        for i, h in enumerate(hits, 1):
            lines.append(f"#{i} {h['source']} page={h.get('page')} crop={h.get('crop')} {h.get('amfu_label') or ''} scope={h.get('evidence_scope')} hybrid={h['score']:.3f} dense={h['dense_score']:.3f} BM25={h['bm25_score']:.3f}\n{h['text']}")
        return "\n\n---\n\n".join(lines)
    except Exception as e:
        return str(e)

def map_view(year_label, metric):
    return district_map_html(year_label or None, metric)

def refresh_years():
    labels = yield_labels()
    return gr.update(choices=labels, value=labels[-1] if labels else None)

with gr.Blocks(title="AgriGeoRAG") as demo:
    gr.Markdown("# AgriGeoRAG\n### Multilingual Geospatial RAG for Farmer Advisory\nAsk in Telugu or English. Always inspect the displayed evidence.")
    with gr.Tab("Farmer Assistant"):
        q = gr.Textbox(label="Question", lines=3, placeholder="వరి పంటకు నారుమడి నిర్వహణ ఎలా చేయాలి?")
        with gr.Row():
            d = gr.Textbox(label="District (optional)", placeholder="Warangal")
            c = gr.Textbox(label="Crop (optional)", placeholder="Paddy / వరి")
            y = gr.Textbox(label="Year (optional)", placeholder="2019 or 2019-20")
            lang = gr.Dropdown(["Telugu", "English"], value="Telugu", label="Answer language")
        b = gr.Button("Ask", variant="primary")
        a = gr.Textbox(label="Answer", lines=8)
        s = gr.Textbox(label="Sources and SQL records", lines=14)
        b.click(ask, [q, d, c, y, lang], [a, s])
    with gr.Tab("District Map"):
        gr.Markdown("Boundaries come from the validated GeoJSON in data/raw/district_boundaries/; colours show stored yield data (all-crops aggregate).")
        with gr.Row():
            labels = yield_labels()
            ys = gr.Dropdown(labels, value=(labels or [None])[-1], label="Agricultural year")
            mt = gr.Dropdown(list(METRICS), value="Yield (t/ha)", label="Metric")
        m = gr.HTML(value="Click 'Draw map'.")
        gr.Button("Draw map").click(map_view, [ys, mt], m)
        gr.Button("Reload year list").click(refresh_years, outputs=ys)
    with gr.Tab("Crop Analytics"):
        with gr.Row():
            ad = gr.Textbox(label="District")
            ac = gr.Textbox(label="Crop")
        rb = gr.Button("Load yield data")
        plot = gr.Plot(label="Yield trend")
        dt = gr.Dataframe(label="Yield records", interactive=False)
        st = gr.Markdown()
        rb.click(analytics, [ad, ac], [dt, st])
        rb.click(trend_plot, [ad], plot)
    with gr.Tab("NDVI observations"):
        gr.Markdown("NDVI time-series observations loaded from data/raw/ndvi/. Their original satellite mission and preprocessing provenance were not verified for this release. NDVI is not yield and is not crop-specific.")
        nd = gr.Textbox(label="District (optional)", placeholder="Adilabad")
        nb = gr.Button("Plot NDVI")
        nplot = gr.Plot()
        nb.click(ndvi_plot, [nd], nplot)
    with gr.Tab("Voice"):
        hw = hardware_status()
        hw_label = (f"NVIDIA GPU acceleration active: {hw['gpu_name']}" if hw["cuda_available"]
                    else "NVIDIA GPU not detected — running in CPU mode; all app features remain available.")
        gr.Markdown(f"**Compute status:** {hw_label}")
        gr.Markdown("Speak in Telugu or English using Chrome's browser speech recognition. The recognized text is editable and is answered by the same evidence-grounded RAG pipeline as Farmer Assistant. Optional gTTS reads the answer aloud. If browser speech recognition is unavailable, type or dictate into the transcript box using your device keyboard.")
        with gr.Row():
            start_voice = gr.Button("🎙️ Start microphone", variant="primary", elem_id="agrigeo-start-voice")
            stop_voice = gr.Button("Stop", elem_id="agrigeo-stop-voice")
            voice_status = gr.Markdown("Choose Telugu or English, then start speaking.", elem_id="agrigeo-voice-status")
        with gr.Row():
            vd = gr.Textbox(label="District (optional)")
            vc = gr.Textbox(label="Crop (optional)")
            vl = gr.Dropdown(["Auto", "Telugu", "English"], value="Telugu", label="Speech / answer language", elem_id="voice-language")
            vs = gr.Checkbox(value=True, label="Read the answer aloud")
        vt = gr.Textbox(label="Recognized transcript (editable) — you can also type here", lines=3, elem_id="voice-transcript")
        vb = gr.Button("Ask question", variant="primary")
        va = gr.Textbox(label="Answer", lines=6)
        vau = gr.Audio(label="Spoken answer", type="filepath", autoplay=False)
        vstat = gr.Markdown()
        vb.click(voice_ask, [vt, vd, vc, vl, vs], [vt, va, vau, vstat])
    with gr.Tab("Knowledge Base"):
        kbbtn = gr.Button("Refresh status")
        kbo = gr.Textbox(lines=5)
        kbbtn.click(kb, outputs=kbo)
        gr.Markdown("Add permitted source CSV/PDF files, then run python ingest.py.")
    with gr.Tab("Evidence Explorer"):
        gr.Markdown("Yield / production questions use structured SQLite records; NDVI questions use NDVI observation records; crop and pest-advisory questions use hybrid PDF retrieval. District and crop names are inferred from the query when their filter boxes are blank.")
        eq = gr.Textbox(label="Search query")
        with gr.Row():
            ed = gr.Textbox(label="District")
            ec = gr.Textbox(label="Crop")
        eb = gr.Button("Retrieve passages")
        eo = gr.Textbox(lines=22, label="Retrieved evidence (SQL records or ranked PDF passages)")
        eb.click(evidence, [eq, ed, ec], eo)
    demo.load(
        None,
        js=r"""() => {
          if (window.__agrigeoVoiceBound) return;
          window.__agrigeoVoiceBound = true;
          let recognition = null;
          let finalText = '';
          const one = (selectors) => {
            for (const selector of selectors) {
              const node = document.querySelector(selector);
              if (node) return node;
            }
            return null;
          };
          const statusNode = () => one(['#agrigeo-voice-status']);
          const setStatus = (message) => {
            const node = statusNode();
            if (node) node.textContent = message;
          };
          const transcriptNode = () => one([
            '#voice-transcript textarea',
            'textarea#voice-transcript',
            '#voice-transcript [contenteditable="true"]'
          ]);
          const setTranscript = (value) => {
            const node = transcriptNode();
            if (!node) { setStatus('Transcript box not found. Reload this page and try again.'); return; }
            const proto = node.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLElement.prototype;
            const descriptor = Object.getOwnPropertyDescriptor(proto, 'value');
            if (descriptor && descriptor.set) descriptor.set.call(node, value);
            else node.textContent = value;
            node.dispatchEvent(new Event('input', { bubbles: true }));
            node.dispatchEvent(new Event('change', { bubbles: true }));
          };
          const startRecognition = () => {
            const SpeechAPI = window.SpeechRecognition || window.webkitSpeechRecognition;
            if (!SpeechAPI) {
              setStatus('This browser does not expose speech recognition. Use recent Chrome, or type/dictate in the transcript box.');
              return;
            }
            try { if (recognition) recognition.abort(); } catch (_) {}
            try {
              recognition = new SpeechAPI();
              recognition.continuous = true;
              recognition.interimResults = true;
              recognition.maxAlternatives = 1;
              const languageNode = one(['#voice-language select', '#voice-language input']);
              const selected = languageNode ? languageNode.value : 'Telugu';
              recognition.lang = selected === 'English' ? 'en-IN' : 'te-IN';
              finalText = '';
              recognition.onstart = () => setStatus('🔴 Listening… speak now.');
              recognition.onresult = (event) => {
                let interim = '';
                for (let i = event.resultIndex; i < event.results.length; i++) {
                  const phrase = event.results[i][0].transcript || '';
                  if (event.results[i].isFinal) finalText += phrase.trim() + ' ';
                  else interim += phrase;
                }
                setTranscript((finalText + interim).trim());
                setStatus(interim ? 'Recognizing: ' + interim : 'Speech recognized. Continue speaking or press Stop.');
              };
              recognition.onerror = (event) => {
                const messages = {
                  'not-allowed': 'Microphone permission was denied. Allow microphone access for this site in Chrome settings.',
                  'audio-capture': 'No microphone was detected. Connect or enable a microphone.',
                  'network': 'Browser speech service network error. Check internet and try again.',
                  'no-speech': 'No speech detected. Try again and speak after Listening appears.'
                };
                setStatus('Speech error: ' + (messages[event.error] || event.error));
              };
              recognition.onend = () => {
                if (finalText.trim()) {
                  setTranscript(finalText.trim());
                  setStatus('Recognition complete. Review the transcript, then click Ask question.');
                } else if ((statusNode()?.textContent || '').includes('Listening')) {
                  setStatus('No speech captured. Click Start microphone and try again.');
                }
              };
              recognition.start();
            } catch (error) {
              setStatus('Could not start speech recognition: ' + (error.message || error));
            }
          };
          document.addEventListener('click', (event) => {
            const target = event.target instanceof Element ? event.target : event.target?.parentElement;
            if (!target) return;
            if (target.closest('#agrigeo-start-voice')) startRecognition();
            if (target.closest('#agrigeo-stop-voice')) {
              if (recognition) {
                try { recognition.stop(); setStatus('Stopping microphone…'); }
                catch (error) { setStatus('Could not stop microphone: ' + (error.message || error)); }
              } else setStatus('Microphone is not running. Click Start microphone first.');
            }
          }, true);
          setStatus('Voice controls ready. Select Telugu or English and click Start microphone.');
        }""",
    )

if __name__ == "__main__":
    demo.queue().launch(server_name="127.0.0.1", server_port=7860, show_error=True)
