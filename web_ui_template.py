"""Result-first responsive HTML/CSS/JS template for western_astrology local web UI.

Layout goals:
- Body font 16px, primary interactive touch targets >= 44px.
- Result-first order: compact essential inputs (advanced settings collapsible;
  auto-collapsed on mobile after calculation with '조회 조건 변경' button) ->
  '승진·보직 참고 타임라인' immediately below query summary & verification status ->
  optional birth-time sensitivity comparison ->
  natal circular chart (zoomable) + plain-text reading table + evidence panels.
- Mobile (390px): zero horizontal scrolling needed to read candidate periods,
  exact aspects, and calculation evidence; chronological monthly candidate list
  is the primary mobile view with in-place expandable cards (날짜 -> 기법 -> 계산 근거),
  while the horizontal timeline is available as a secondary toggle view.
"""

from __future__ import annotations

INDEX_HTML = r"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>승진·보직 참고 타임라인</title>
  <style>
    :root {
      --bg: #f4f6fa;
      --card: #ffffff;
      --border: #d5deea;
      --text: #162030;
      --muted: #4b5a70;
      --primary: #1d4ed8;
      --primary-hover: #1e40af;
      --true-sa: #2563eb;
      --true-sa-bg: #eff6ff;
      --naibod-sa: #0f766e;
      --naibod-sa-bg: #f0fdfa;
      --sp-moon: #b45309;
      --sp-moon-bg: #fffbeb;
      --schedule: #6d28d9;
      --schedule-bg: #f5f3ff;
      --danger: #b91c1c;
      --danger-bg: #fef2f2;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: "Segoe UI", "Malgun Gothic", Arial, sans-serif;
      font-size: 16px;
      line-height: 1.55;
      -webkit-text-size-adjust: 100%;
    }
    .container {
      max-width: 1260px;
      margin: 0 auto;
      padding: 18px 22px 48px;
    }
    header {
      margin-bottom: 16px;
    }
    h1 {
      margin: 0 0 6px;
      font-size: 26px;
      line-height: 1.3;
      color: #0f172a;
    }
    .lead-copy {
      margin: 0;
      font-size: 16px;
      color: var(--muted);
    }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 20px;
      margin-bottom: 18px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }
    .card h2 {
      margin: 0 0 12px;
      font-size: 19px;
      line-height: 1.35;
      color: #0f172a;
    }
    .card h3 {
      margin: 0 0 8px;
      font-size: 17px;
      color: #0f172a;
    }
    .muted {
      color: var(--muted);
      font-size: 14.5px;
    }
    .hidden { display: none !important; }

    /* Input form: essential first, advanced collapsible */
    .collapsed-bar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .collapsed-summary {
      font-size: 15px;
      font-weight: 600;
      color: #1e293b;
    }
    .collapsed-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      width: 100%;
    }
    .form-grid-primary {
      display: grid;
      grid-template-columns: repeat(3, minmax(180px, 1fr));
      gap: 12px 14px;
    }
    .form-grid-advanced {
      display: grid;
      grid-template-columns: repeat(3, minmax(180px, 1fr));
      gap: 12px 14px;
      margin-top: 12px;
    }
    .field {
      display: flex;
      flex-direction: column;
      gap: 5px;
    }
    .field label {
      font-size: 14px;
      font-weight: 600;
      color: #334155;
    }
    .field input,
    .field select,
    .field textarea {
      min-height: 44px;
      padding: 8px 11px;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      font-size: 16px;
      font-family: inherit;
      color: var(--text);
      background: #fff;
      width: 100%;
    }
    .field.has-error input,
    .field.has-error select,
    .field.has-error textarea {
      border-color: var(--danger);
      background: var(--danger-bg);
    }
    .field-error {
      color: var(--danger);
      font-size: 14px;
      white-space: pre-line;
      min-height: 0;
    }
    .actions {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
      margin-top: 14px;
    }
    button {
      min-height: 44px;
      padding: 9px 16px;
      border-radius: 8px;
      border: 1px solid #cbd5e1;
      background: #fff;
      color: #1e293b;
      font-size: 15px;
      font-weight: 600;
      font-family: inherit;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
    }
    button.primary {
      background: var(--primary);
      border-color: var(--primary);
      color: #fff;
    }
    button.primary:hover { background: var(--primary-hover); }
    button:hover { background: #f1f5f9; }
    button:disabled { opacity: 0.55; cursor: not-allowed; }

    details {
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      padding: 8px 14px 12px;
      margin-top: 12px;
      background: #fcfdff;
    }
    details summary {
      min-height: 44px;
      display: block;
      padding: 10px 0;
      cursor: pointer;
      font-weight: 700;
      font-size: 15.5px;
      line-height: 1.45;
      color: #0f172a;
      list-style: none;
    }
    details summary::-webkit-details-marker { display: none; }
    details summary::before {
      content: "▸";
      display: inline-block;
      margin-right: 8px;
      color: var(--primary);
      font-size: 14px;
    }
    details[open] summary::before {
      content: "▾";
    }

    .alert-error {
      margin-top: 12px;
      padding: 12px 14px;
      border-radius: 8px;
      border: 1px solid #fecaca;
      background: var(--danger-bg);
      color: var(--danger);
      font-size: 15px;
      white-space: pre-line;
      display: none;
    }
    .limitation-box {
      margin-top: 12px;
      padding: 14px 16px;
      border-radius: 8px;
      border: 1px solid #f59e0b;
      background: #fffbeb;
      color: #78350f;
      font-size: 15px;
      display: none;
    }
    .job-change-result {
      margin-top: 12px;
      padding: 14px 16px;
      border-radius: 8px;
      border: 1px solid #cbd5e1;
      background: #f8fafc;
      color: #0f172a;
      font-size: 15px;
    }
    .limitation-box h3 {
      margin: 0 0 6px;
      font-size: 16px;
      color: #92400e;
    }
    .limitation-box p { margin: 5px 0; }
    .stale-notice {
      margin-top: 10px;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid #fde68a;
      background: #fffbeb;
      color: #92400e;
      font-size: 14.5px;
      display: none;
    }

    /* Result header: query summary + verification status */
    .result-top-bar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 10px 14px;
      border-radius: 8px;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      margin-bottom: 10px;
      font-size: 15px;
    }
    .verification-box {
      margin-bottom: 14px;
      padding: 11px 14px;
      border-radius: 8px;
      border: 1px solid #cbd5e1;
      background: #f1f5f9;
      color: #1e293b;
      font-size: 15px;
    }
    .empty-notice {
      margin: 12px 0;
      padding: 14px 16px;
      border-radius: 8px;
      border: 1px solid #cbd5e1;
      background: #f8fafc;
      color: #334155;
      font-size: 15.5px;
    }

    /* Technique toggles */
    .toolbar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 12px;
    }
    .toggles {
      display: flex;
      flex-wrap: wrap;
      gap: 8px 14px;
      align-items: center;
    }
    .toggles label {
      min-height: 44px;
      padding: 4px 10px;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      background: #f8fafc;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
      font-size: 15px;
      font-weight: 600;
    }
    .toggles input[type="checkbox"] {
      width: 18px;
      height: 18px;
      margin: 0;
    }
    .swatch {
      width: 12px;
      height: 12px;
      border-radius: 3px;
      display: inline-block;
      flex-shrink: 0;
    }
    .tech-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 13.5px;
      font-weight: 700;
      border: 1px solid transparent;
    }
    .tech-pill.true_solar_arc { background: var(--true-sa-bg); color: #1d4ed8; border-color: #bfdbfe; }
    .tech-pill.naibod_solar_arc { background: var(--naibod-sa-bg); color: #0f766e; border-color: #99f6e4; }
    .tech-pill.secondary_progressed_moon { background: var(--sp-moon-bg); color: #92400e; border-color: #fde68a; }
    .tech-pill.company_schedule { background: var(--schedule-bg); color: #5b21b6; border-color: #ddd6fe; }

    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 700;
      background: #e2e8f0;
      color: #1e293b;
    }
    .badge.warn { background: #fef3c7; color: #92400e; }
    .badge.changed { background: #dbeafe; color: #1e40af; }
    .badge.unavailable { background: #fee2e2; color: #991b1b; }

    /* Desktop horizontal timeline */
    .year-nav {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    .year-btn {
      min-height: 44px;
      padding: 6px 12px;
      font-size: 14.5px;
    }
    .year-btn.active {
      background: #0f172a;
      color: #fff;
      border-color: #0f172a;
    }
    .timeline-scroll {
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      border-radius: 8px;
    }
    .timeline-box {
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      overflow: hidden;
      background: #fff;
      min-width: 720px;
    }
    .month-header {
      display: grid;
      grid-template-columns: 175px 1fr;
      background: #f8fafc;
      border-bottom: 1px solid #cbd5e1;
      font-size: 13.5px;
      font-weight: 700;
      color: #334155;
    }
    .month-header .row-title {
      padding: 9px 10px;
      border-right: 1px solid #cbd5e1;
    }
    .month-track {
      position: relative;
      height: 36px;
    }
    .month-cell {
      position: absolute;
      top: 0;
      bottom: 0;
      border-right: 1px solid #e2e8f0;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 13px;
    }
    .tech-row {
      display: grid;
      grid-template-columns: 175px 1fr;
      border-bottom: 1px solid #e2e8f0;
    }
    .tech-row:last-child { border-bottom: none; }
    .tech-row .row-title {
      padding: 10px;
      border-right: 1px solid #cbd5e1;
      font-size: 14px;
      font-weight: 700;
      background: #fcfdff;
      display: flex;
      flex-direction: column;
      justify-content: center;
      gap: 2px;
    }
    .row-sub {
      font-size: 12.5px;
      font-weight: 400;
      color: var(--muted);
    }
    .track {
      position: relative;
      min-height: 48px;
      background: #ffffff;
    }
    .grid-line {
      position: absolute;
      top: 0;
      bottom: 0;
      border-left: 1px dashed #eef2f7;
      pointer-events: none;
    }
    .out-of-query {
      position: absolute;
      top: 0;
      bottom: 0;
      background: rgba(148, 163, 184, 0.14);
      pointer-events: none;
    }
    .bar {
      position: absolute;
      height: 24px;
      border-radius: 4px;
      cursor: pointer;
      display: flex;
      align-items: center;
      padding: 0 7px;
      font-size: 12.5px;
      font-weight: 600;
      color: #fff;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      min-width: 6px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.15);
    }
    .bar.true_solar_arc { background: rgba(37, 99, 235, 0.82); border: 1px solid #1d4ed8; }
    .bar.naibod_solar_arc { background: rgba(15, 118, 110, 0.82); border: 1px solid #115e59; }
    .bar.secondary_progressed_moon { background: rgba(180, 83, 9, 0.86); border: 1px solid #92400e; }
    .bar.schedule-bar {
      background: repeating-linear-gradient(
        -45deg,
        rgba(109, 40, 217, 0.14),
        rgba(109, 40, 217, 0.14) 6px,
        rgba(109, 40, 217, 0.28) 6px,
        rgba(109, 40, 217, 0.28) 12px
      );
      border: 1.5px dashed #6d28d9;
      color: #4c1d95;
      cursor: default;
    }
    .bar.continues-left {
      border-left: 2px dotted rgba(255, 255, 255, 0.9);
      border-top-left-radius: 0;
      border-bottom-left-radius: 0;
    }
    .bar.continues-right {
      border-right: 2px dotted rgba(255, 255, 255, 0.9);
      border-top-right-radius: 0;
      border-bottom-right-radius: 0;
    }
    .bar.clipped-left {
      border-left: 3px dashed #fde047 !important;
      border-top-left-radius: 0;
      border-bottom-left-radius: 0;
    }
    .bar.clipped-right {
      border-right: 3px dashed #fde047 !important;
      border-top-right-radius: 0;
      border-bottom-right-radius: 0;
    }
    .bar.selected {
      outline: 2.5px solid #0f172a;
      z-index: 4;
    }
    .exact-marker {
      position: absolute;
      width: 12px;
      height: 12px;
      background: #facc15;
      border: 2px solid #0f172a;
      transform: translate(-50%, -50%) rotate(45deg);
      cursor: pointer;
      z-index: 5;
    }
    .detail-panel {
      margin-top: 14px;
      padding: 14px 16px;
      border-radius: 10px;
      border: 1px solid #cbd5e1;
      background: #f8fafc;
      font-size: 15.5px;
    }
    .detail-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(220px, 1fr));
      gap: 10px 18px;
      margin-top: 10px;
    }
    .detail-label {
      display: inline-block;
      font-weight: 700;
      color: #0f172a;
      margin-right: 6px;
    }

    /* Mobile primary monthly candidate list (zero horizontal scroll) */
    .mobile-monthly-view {
      display: none;
    }
    .month-nav {
      display: grid;
      grid-template-columns: auto minmax(0, 1fr) auto;
      gap: 6px;
      align-items: center;
      margin-bottom: 12px;
    }
    .month-nav button {
      white-space: nowrap;
      padding: 8px 10px;
      font-size: 14px;
    }
    .month-nav select {
      min-height: 44px;
      width: 100%;
      min-width: 0;
      padding: 8px 6px;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      font-size: 15px;
      font-weight: 700;
      text-align: center;
      background: #fff;
      color: #0f172a;
    }
    .m-card-list {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .m-card {
      border: 1px solid #cbd5e1;
      border-radius: 10px;
      background: #fff;
      overflow: hidden;
    }
    .m-card.schedule-card {
      border: 1.5px dashed #6d28d9;
      background: #faf5ff;
      padding: 12px 14px;
    }
    .m-card-btn {
      width: 100%;
      min-height: 44px;
      padding: 12px 14px;
      border: none;
      border-radius: 0;
      background: #fff;
      color: var(--text);
      text-align: left;
      display: flex;
      flex-direction: column;
      align-items: stretch;
      gap: 8px;
      font-weight: 400;
      cursor: pointer;
    }
    .m-card-btn:hover { background: #f8fafc; }
    .m-card-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .m-card-title {
      font-size: 16px;
      font-weight: 700;
      color: #0f172a;
    }
    .m-card-row {
      display: flex;
      flex-wrap: wrap;
      gap: 4px 8px;
      font-size: 15px;
      line-height: 1.45;
    }
    .m-row-tag {
      display: inline-block;
      padding: 1px 8px;
      border-radius: 6px;
      background: #eef2f7;
      color: #334155;
      font-size: 13.5px;
      font-weight: 700;
    }
    .m-card-body {
      padding: 12px 14px 14px;
      border-top: 1px solid #e2e8f0;
      background: #f8fafc;
      display: flex;
      flex-direction: column;
      gap: 10px;
      font-size: 15px;
    }
    .m-detail-block {
      padding: 9px 11px;
      border-radius: 8px;
      background: #fff;
      border: 1px solid #e2e8f0;
    }
    .m-detail-block h4 {
      margin: 0 0 5px;
      font-size: 14px;
      color: var(--primary);
    }
    .mobile-secondary-btn {
      display: none;
      width: 100%;
      margin-top: 12px;
      background: #f8fafc;
    }

    /* Legend */
    .legend-panel {
      margin-top: 14px;
      padding: 12px 14px;
      border-radius: 10px;
      border: 1px solid #e2e8f0;
      background: #f8fafc;
      font-size: 14.5px;
      color: #334155;
    }
    .legend-list {
      margin: 0;
      padding: 0;
      list-style: none;
      display: grid;
      gap: 7px;
    }
    .legend-item {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 7px;
    }
    .diamond-sample {
      width: 10px;
      height: 10px;
      background: #facc15;
      border: 2px solid #0f172a;
      transform: rotate(45deg);
      display: inline-block;
      flex-shrink: 0;
    }
    .continue-sample {
      width: 18px;
      height: 10px;
      background: #2563eb;
      border-left: 2px dotted #fff;
      border-right: 2px dotted #fff;
      display: inline-block;
      flex-shrink: 0;
    }
    .clip-sample {
      width: 18px;
      height: 10px;
      background: #2563eb;
      border-left: 3px dashed #fde047;
      border-right: 3px dashed #fde047;
      display: inline-block;
      flex-shrink: 0;
    }
    .schedule-sample {
      width: 18px;
      height: 10px;
      background: repeating-linear-gradient(
        -45deg,
        rgba(109, 40, 217, 0.14),
        rgba(109, 40, 217, 0.14) 4px,
        rgba(109, 40, 217, 0.3) 4px,
        rgba(109, 40, 217, 0.3) 8px
      );
      border: 1.5px dashed #6d28d9;
      display: inline-block;
      flex-shrink: 0;
    }

    /* Natal Chart + Plain-text Reading Table (below timeline) */
    .chart-reading-grid {
      display: grid;
      grid-template-columns: minmax(0, 1.1fr) minmax(300px, 0.9fr);
      gap: 18px;
      align-items: start;
    }
    .chart-pane {
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      padding: 12px;
      background: #fcfdff;
      text-align: center;
    }
    .chart-pane-actions {
      display: flex;
      justify-content: flex-end;
      margin-bottom: 8px;
    }
    .svg-wrap {
      overflow: hidden;
      text-align: center;
    }
    .svg-wrap svg {
      max-width: 100%;
      height: auto;
      display: block;
      margin: 0 auto;
    }
    .reading-pane {
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      padding: 14px 16px;
      background: #fcfdff;
      font-size: 15.5px;
    }
    .reading-section {
      margin-bottom: 14px;
    }
    .reading-section:last-child { margin-bottom: 0; }
    .reading-section h4 {
      margin: 0 0 6px;
      font-size: 15px;
      color: #0f172a;
      border-bottom: 1px solid #e2e8f0;
      padding-bottom: 4px;
    }
    .reading-list {
      margin: 0;
      padding: 0;
      list-style: none;
      display: grid;
      gap: 4px;
      font-size: 15px;
    }
    .cusp-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 4px 10px;
      font-size: 14.5px;
    }

    /* Chart zoom modal */
    .zoom-modal {
      position: fixed;
      inset: 0;
      z-index: 1000;
      background: rgba(15, 23, 42, 0.78);
      display: flex;
      flex-direction: column;
      padding: 12px;
    }
    .zoom-modal-bar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      background: #fff;
      padding: 10px 14px;
      border-radius: 10px 10px 0 0;
      border-bottom: 1px solid #cbd5e1;
    }
    .zoom-controls {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .zoom-stage {
      flex: 1;
      overflow: auto;
      background: #fff;
      border-radius: 0 0 10px 10px;
      padding: 12px;
      -webkit-overflow-scrolling: touch;
    }
    .zoom-inner {
      transform-origin: top left;
      display: inline-block;
    }

    /* Sensitivity & Evidence Tables */
    .sensitivity-note {
      margin: 10px 0 12px;
      padding: 10px 12px;
      border-radius: 8px;
      background: #eff6ff;
      border: 1px solid #bfdbfe;
      color: #1e3a8a;
      font-size: 15px;
      font-weight: 600;
    }
    .sens-col-sub {
      font-size: 13.5px;
      font-weight: 400;
      color: var(--muted);
      margin-top: 3px;
    }
    .diff-added { color: #0f766e; font-weight: 700; }
    .diff-dropped { color: #b91c1c; font-weight: 700; }
    .sens-event-list {
      margin: 6px 0 0;
      padding-left: 18px;
      font-size: 14px;
      color: #334155;
    }
    .sens-unavailable-box {
      padding: 8px 10px;
      border-radius: 6px;
      background: #fef2f2;
      border: 1px solid #fecaca;
      color: #991b1b;
      font-size: 14px;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 14.5px;
      margin-top: 10px;
    }
    th, td {
      border: 1px solid #e2e8f0;
      padding: 8px 10px;
      text-align: left;
      vertical-align: top;
    }
    th {
      background: #f1f5f9;
      font-weight: 700;
    }
    .table-wrap { overflow-x: auto; }

    /* Responsive Breakpoints */
    @media (max-width: 960px) {
      .form-grid-primary,
      .form-grid-advanced {
        grid-template-columns: repeat(2, minmax(160px, 1fr));
      }
      .chart-reading-grid {
        grid-template-columns: 1fr;
      }
    }
    @media (max-width: 768px) {
      .container {
        padding: 12px 12px 36px;
      }
      h1 { font-size: 22px; }
      .card {
        padding: 14px 14px;
      }
      .form-grid-primary,
      .form-grid-advanced {
        grid-template-columns: 1fr;
      }
      .actions {
        flex-direction: column;
        align-items: stretch;
      }
      .actions button {
        width: 100%;
      }
      .toggles label {
        flex: 1 1 100%;
      }
      .detail-grid {
        grid-template-columns: 1fr;
      }
      /* Mobile defaults: monthly card list primary, horizontal timeline secondary */
      .mobile-monthly-view {
        display: block;
      }
      .mobile-secondary-btn {
        display: inline-flex;
      }
      .desktop-timeline-view {
        display: none;
        margin-top: 12px;
      }
      .desktop-timeline-view.mobile-expanded {
        display: block;
      }
      .input-form-panel.mobile-collapsed {
        display: none;
      }
      .month-header,
      .tech-row {
        grid-template-columns: 130px 1fr;
      }
    }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>승진·보직 참고 타임라인</h1>
    </header>

    <!-- 1. Compact Input Section (Essential first, Advanced collapsible, Mobile auto-collapse after submit) -->
    <section class="card" id="input-card">
      <div id="input-collapsed-bar" class="collapsed-bar hidden">
        <div class="collapsed-summary" id="collapsed-summary-text">조회 조건 적용됨</div>
        <div class="collapsed-actions">
          <button type="button" id="btn-edit-inputs">조회 조건 변경</button>
          <button type="button" id="btn-download-json-compact">전체 결과 JSON 다운로드</button>
        </div>
      </div>

      <div id="input-form-panel" class="input-form-panel">
        <h2>조회 조건 입력</h2>
        <form id="report-form" method="post" novalidate>
          <div class="form-grid-primary">
            <div class="field" id="wrap-birth_date">
              <label for="birth_date">출생일 (YYYY-MM-DD)</label>
              <input id="birth_date" name="birth_date" type="text" value="2000-01-01" placeholder="2000-01-01" />
              <div class="field-error" id="err-birth_date"></div>
            </div>
            <div class="field" id="wrap-birth_time">
              <label for="birth_time">현지 출생시각 (HH:MM)</label>
              <input id="birth_time" name="birth_time" type="text" value="12:00" placeholder="12:00" />
              <div class="field-error" id="err-birth_time"></div>
            </div>
            <div class="field" id="wrap-lat">
              <label for="lat">출생지 위도 (북위 +, 남위 -)</label>
              <input id="lat" name="lat" type="text" value="37.5665" />
              <div class="field-error" id="err-lat"></div>
            </div>
            <div class="field" id="wrap-lon">
              <label for="lon">출생지 경도 (동경 +, 서경 -)</label>
              <input id="lon" name="lon" type="text" value="126.9780" />
              <div class="field-error" id="err-lon"></div>
            </div>
            <div class="field" id="wrap-start_date">
              <label for="start_date">조회 시작일 (YYYY-MM-DD)</label>
              <input id="start_date" name="start_date" type="text" value="2026-01-01" />
              <div class="field-error" id="err-start_date"></div>
            </div>
            <div class="field" id="wrap-end_date">
              <label for="end_date">조회 종료일 (YYYY-MM-DD)</label>
              <input id="end_date" name="end_date" type="text" value="2029-12-31" />
              <div class="field-error" id="err-end_date"></div>
            </div>
          </div>

          <details id="advanced-settings">
            <summary>고급 설정 (시간대 · 오브 · DST · 회사 일정 · 오차 비교)</summary>
            <div class="form-grid-advanced">
              <div class="field" id="wrap-birth_tz">
                <label for="birth_tz">출생 시간대 (IANA)</label>
                <input id="birth_tz" name="birth_tz" list="tz-list" value="Asia/Seoul" />
                <div class="field-error" id="err-birth_tz"></div>
              </div>
              <div class="field" id="wrap-query_tz">
                <label for="query_tz">조회 시간대 (IANA)</label>
                <input id="query_tz" name="query_tz" list="tz-list" value="Asia/Seoul" />
                <div class="field-error" id="err-query_tz"></div>
              </div>
              <div class="field" id="wrap-natal_orb">
                <label for="natal_orb">출생 오브 (도, 기본 3.0°)</label>
                <input id="natal_orb" name="natal_orb" type="text" value="3.0" />
                <div class="field-error" id="err-natal_orb"></div>
              </div>
              <div class="field" id="wrap-timing_orb">
                <label for="timing_orb">시기 오브 (도, 기본 0.5°)</label>
                <input id="timing_orb" name="timing_orb" type="text" value="0.5" />
                <div class="field-error" id="err-timing_orb"></div>
              </div>
              <div class="field" id="wrap-fold">
                <label for="fold">DST 중복 시각 선택 (선택)</label>
                <select id="fold" name="fold">
                  <option value="">자동 (중복 시 안내)</option>
                  <option value="0">fold=0 (서머타임 해제 전)</option>
                  <option value="1">fold=1 (서머타임 해제 후)</option>
                </select>
                <div class="field-error" id="err-fold"></div>
              </div>
              <div class="field" id="wrap-schedule_periods">
                <label for="schedule_periods">확인된 회사 정기인사 일정 (선택)</label>
                <input id="schedule_periods" name="schedule_periods" type="text" placeholder="예: 2027-01-10~2027-01-20" />
                <div class="field-error" id="err-schedule_periods"></div>
              </div>
              <div class="field" id="wrap-time_offset_minutes">
                <label for="time_offset_minutes">출생시각 오차 비교 (선택)</label>
                <select id="time_offset_minutes" name="time_offset_minutes">
                  <option value="0" selected>비교 안 함</option>
                  <option value="5">±5분</option>
                  <option value="15">±15분</option>
                  <option value="30">±30분</option>
                  <option value="60">±60분</option>
                </select>
                <div class="field-error" id="err-time_offset_minutes"></div>
              </div>
            </div>
          </details>

          <datalist id="tz-list">
            <option value="Asia/Seoul"></option>
            <option value="America/New_York"></option>
            <option value="America/Chicago"></option>
            <option value="America/Los_Angeles"></option>
            <option value="America/Detroit"></option>
            <option value="Europe/Paris"></option>
            <option value="Europe/Berlin"></option>
            <option value="Europe/London"></option>
            <option value="Australia/Sydney"></option>
            <option value="UTC"></option>
          </datalist>

          <div class="actions">
            <button type="submit" class="primary" id="btn-submit">계산 및 타임라인 생성</button>
            <button type="button" id="btn-seoul-preset">서울 예제 불러오기</button>
            <button type="button" id="btn-download-json" class="hidden">전체 결과 JSON 다운로드</button>
            <span id="status-msg" class="muted"></span>
          </div>
          <div id="global-error" class="alert-error"></div>
          <div id="limitation-box" class="limitation-box" role="alert"></div>
          <div id="stale-notice" class="stale-notice">입력값이 변경되었습니다. 새 조건의 결과를 보려면 [계산 및 타임라인 생성]을 다시 눌러 주세요.</div>
        </form>
      </div>
    </section>

    <!-- D3: External job-change case registration and D1 rule comparison -->
    <section class="card" id="job-change-card">
      <h2>이직 메뉴</h2>
      <p class="muted">외부 회사 이직만 첫 검증 표본에 포함합니다. 입력한 실제 기록은 D1 기준일과 계산 결과에 대조됩니다.</p>
      <div class="form-grid-advanced">
        <div class="field">
          <label for="job-event-type">사건 유형</label>
          <select id="job-event-type">
            <option value="외부 회사 이직">외부 회사 이직</option>
            <option value="동일 회사 내부 승진·보직 이동">동일 회사 내부 승진·보직 이동</option>
            <option value="계열사 전적">계열사 전적</option>
            <option value="합병에 따른 소속 변경">합병에 따른 소속 변경</option>
            <option value="퇴직 후 첫 취업">퇴직 후 첫 취업</option>
            <option value="기타">기타</option>
          </select>
        </div>
        <div class="field">
          <label for="job-relation">이전 회사와 새 회사의 관계</label>
          <select id="job-relation">
            <option value="별도 회사">별도 회사</option>
            <option value="동일 회사">동일 회사</option>
            <option value="계열사">계열사</option>
            <option value="합병·법적 승계">합병·법적 승계</option>
            <option value="미확인">미확인</option>
          </select>
        </div>
        <div class="field">
          <label for="job-prev">이전 직장·직무</label>
          <input id="job-prev" type="text" placeholder="예: 가상 A사 제품 책임자" />
        </div>
        <div class="field">
          <label for="job-next">새 직장·직무</label>
          <input id="job-next" type="text" placeholder="예: 가상 B사 제품 본부장" />
        </div>
        <div class="field">
          <label for="job-actual">실제 직무 시작일 (YYYY-MM-DD)</label>
          <input id="job-actual" type="text" placeholder="미확인" />
        </div>
        <div class="field">
          <label for="job-effective">입사 효력일 (YYYY-MM-DD)</label>
          <input id="job-effective" type="text" placeholder="미확인" />
        </div>
        <div class="field">
          <label for="job-precision">날짜 정밀도</label>
          <select id="job-precision">
            <option value="일">일</option>
            <option value="월">월</option>
            <option value="연도">연도</option>
            <option value="기간">기간</option>
            <option value="미확인">미확인</option>
          </select>
        </div>
        <div class="field">
          <label for="job-timezone">근무지 시간대</label>
          <input id="job-timezone" type="text" list="tz-list" placeholder="예: Asia/Seoul" />
        </div>
        <div class="field">
          <label for="job-source">사건 날짜 출처 링크</label>
          <input id="job-source" type="text" placeholder="https://..." />
        </div>
      </div>
      <div class="action-row">
        <button type="button" id="btn-evaluate-job" class="secondary">이직 사례 판정 및 대조</button>
        <span class="muted">출생자료와 조회기간을 먼저 입력해 주세요.</span>
      </div>
      <div id="job-change-result" class="job-change-result hidden"></div>
    </section>

    <!-- D4: Retirement event registration and career-timing comparison -->
    <section class="card" id="retirement-card">
      <h2>퇴직 메뉴</h2>
      <p class="muted">자발 퇴사·정년 퇴직·비자발 종료를 구분하고 확인된 퇴직 효력일만 계산 기준으로 대조합니다.</p>
      <div class="form-grid-advanced">
        <div class="field">
          <label for="retirement-event-type">퇴직 유형</label>
          <select id="retirement-event-type">
            <option value="자발 퇴사">자발 퇴사</option>
            <option value="정년 퇴직">정년 퇴직</option>
            <option value="비자발 종료">비자발 종료</option>
            <option value="유형 미확정">퇴직 (유형 미확정)</option>
            <option value="기타">기타</option>
          </select>
        </div>
        <div class="field">
          <label for="retirement-company">퇴직 직장</label>
          <input id="retirement-company" type="text" placeholder="예: 가상 A사" />
        </div>
        <div class="field">
          <label for="retirement-role">퇴직 직무</label>
          <input id="retirement-role" type="text" placeholder="예: 제품 책임자" />
        </div>
        <div class="field">
          <label for="retirement-actual">실제 퇴직일 (YYYY-MM-DD)</label>
          <input id="retirement-actual" type="text" placeholder="미확인" />
        </div>
        <div class="field">
          <label for="retirement-effective">퇴직 효력일 (YYYY-MM-DD)</label>
          <input id="retirement-effective" type="text" placeholder="미확인" />
        </div>
        <div class="field">
          <label for="retirement-precision">날짜 정밀도</label>
          <select id="retirement-precision">
            <option value="일">일</option>
            <option value="월">월</option>
            <option value="연도">연도</option>
            <option value="기간">기간</option>
            <option value="미확인">미확인</option>
          </select>
        </div>
        <div class="field">
          <label for="retirement-timezone">퇴직 근무지 시간대</label>
          <input id="retirement-timezone" type="text" list="tz-list" placeholder="예: Asia/Seoul" />
        </div>
        <div class="field">
          <label for="retirement-source">퇴직 날짜 출처 링크</label>
          <input id="retirement-source" type="text" placeholder="https://..." />
        </div>
      </div>
      <div class="action-row">
        <button type="button" id="btn-evaluate-retirement" class="secondary">퇴직 사례 판정 및 대조</button>
        <span class="muted">출생자료와 조회기간을 먼저 입력해 주세요.</span>
      </div>
      <div id="retirement-result" class="job-change-result hidden"></div>
    </section>

    <!-- H1: Income event registration and reference-date comparison -->
    <section class="card" id="income-event-card">
      <h2>돈 버는 운</h2>
      <p class="muted">연봉 인상은 인상 효력일, 성과급은 실제 지급일을 대조 기준으로 사용합니다. 통보일과 결정일은 별도로 기록하며, 월·연도·기간 정밀도는 날짜 대조를 보류합니다.</p>
      <div class="verification-box income-verification-status">
        <strong>실제 사례 검증 중</strong> — 연봉 인상 적격 사례 1건 · 성과급 실제 지급 적격 사례 0건.
        이번 화면 검수는 기존 합성 사례를 사용합니다.
      </div>
      <div class="form-grid-advanced">
        <div class="field">
          <label for="income-event-type">소득 사건 유형</label>
          <select id="income-event-type">
            <option value="연봉 인상">연봉 인상</option>
            <option value="성과급 지급">성과급 지급</option>
            <option value="기타">기타</option>
          </select>
        </div>
        <div class="field">
          <label for="income-employer">회사</label>
          <input id="income-employer" type="text" placeholder="예: 가상 A사" />
        </div>
        <div class="field">
          <label for="income-role">직무</label>
          <input id="income-role" type="text" placeholder="예: 제품 책임자" />
        </div>
        <div class="field">
          <label for="income-notice">통보일 (YYYY-MM-DD)</label>
          <input id="income-notice" type="text" placeholder="미확인" />
        </div>
        <div class="field">
          <label for="income-decision">결정일 (YYYY-MM-DD)</label>
          <input id="income-decision" type="text" placeholder="미확인" />
        </div>
        <div class="field" id="income-raise-date-field">
          <label for="income-raise-effective">연봉 인상 효력일</label>
          <input id="income-raise-effective" type="text" placeholder="일: YYYY-MM-DD · 월: YYYY-MM · 연도: YYYY · 기간: 시작일 ~ 종료일" />
        </div>
        <div class="field hidden" id="income-bonus-date-field">
          <label for="income-bonus-paid">성과급 실제 지급일</label>
          <input id="income-bonus-paid" type="text" placeholder="일: YYYY-MM-DD · 월: YYYY-MM · 연도: YYYY · 기간: 시작일 ~ 종료일" />
        </div>
        <div class="field">
          <label for="income-precision">기준일 정밀도</label>
          <select id="income-precision">
            <option value="일">일</option>
            <option value="월">월</option>
            <option value="연도">연도</option>
            <option value="기간">기간</option>
            <option value="미확인">미확인</option>
          </select>
        </div>
        <div class="field">
          <label for="income-timezone">근무지 시간대</label>
          <input id="income-timezone" type="text" list="tz-list" placeholder="예: Asia/Seoul" />
        </div>
        <div class="field">
          <label for="income-source">사건 날짜 출처 링크</label>
          <input id="income-source" type="text" placeholder="https://..." />
        </div>
      </div>
      <div class="action-row">
        <button type="button" id="btn-evaluate-income-event" class="secondary">소득 사건 판정 및 대조</button>
        <span class="muted">출생자료와 조회기간을 먼저 입력해 주세요.</span>
      </div>
      <div id="income-event-result" class="job-change-result hidden"></div>
    </section>

    <!-- 2. RESULT FIRST: Timeline immediately below query period & verification status -->
    <div id="results-root" class="hidden">
      <section class="card" id="timeline-card">
        <h2>조회 결과</h2>

        <div class="result-top-bar" id="query-summary-bar"></div>
        <div id="verification-status" class="verification-box">
          <strong>검증 상태</strong> — 정확각은 점성술 계산상 각도가 성립하는 시점입니다. 실제 인사 시기를 좁히는 데 도움이 되는지는 검증 중입니다.
        </div>

        <div class="toolbar">
          <div class="toggles" aria-label="기법 표시 필터">
            <label>
              <input type="checkbox" class="tech-toggle" data-tech="true_solar_arc" checked />
              <span class="swatch" style="background: var(--true-sa)"></span>True Solar Arc
            </label>
            <label>
              <input type="checkbox" class="tech-toggle" data-tech="naibod_solar_arc" checked />
              <span class="swatch" style="background: var(--naibod-sa)"></span>Naibod Solar Arc
            </label>
            <label>
              <input type="checkbox" class="tech-toggle" data-tech="secondary_progressed_moon" checked />
              <span class="swatch" style="background: var(--sp-moon)"></span>이차 진행 달 (SP Moon)
            </label>
          </div>
        </div>

        <div id="empty-timeline-notice" class="empty-notice hidden"></div>

        <!-- Mobile Primary View: Chronological Monthly Candidate List (Zero horizontal scroll) -->
        <div id="mobile-monthly-view" class="mobile-monthly-view">
          <div class="month-nav">
            <button type="button" id="btn-prev-month">◀ 이전 달</button>
            <select id="month-select" aria-label="조회 월 선택"></select>
            <button type="button" id="btn-next-month">다음 달 ▶</button>
          </div>
          <div id="mobile-month-list" class="m-card-list"></div>
          <button type="button" id="btn-toggle-horiz-timeline" class="mobile-secondary-btn">
            가로 타임라인 보기 (보조 보기)
          </button>
        </div>

        <!-- Desktop Primary View (Secondary toggle view on Mobile) -->
        <div id="desktop-timeline-view" class="desktop-timeline-view">
          <div class="toolbar" style="margin-bottom: 10px;">
            <span class="muted" id="year-view-caption">연도별 월간 타임라인</span>
            <div class="year-nav" id="year-nav"></div>
          </div>
          <div class="timeline-scroll">
            <div id="timeline-container" class="timeline-box"></div>
          </div>
          <div id="event-detail" class="detail-panel">
            타임라인의 후보 기간 띠 또는 정확각 마커를 클릭하면 날짜와 계산 근거를 확인할 수 있습니다.
          </div>
        </div>

        <div id="timeline-legend" class="legend-panel">
          <ul class="legend-list">
            <li class="legend-item">
              <span class="swatch" style="background: var(--true-sa)"></span>
              <strong>후보 기간</strong> — 설정한 오브 안에서 점성술 각이 형성되는 기간입니다.
            </li>
            <li class="legend-item">
              <span class="diamond-sample"></span>
              <strong>정확각</strong> — 설정한 각도가 정확히 성립하는 시점입니다. 승진이나 발령의 예정일로 해석하지 않습니다.
            </li>
          </ul>
          <details id="legend-more">
            <summary>표시 기준 더 보기</summary>
            <ul class="legend-list">
              <li class="legend-item">
                <span class="continue-sample"></span>
                <strong>연도 연속 구간 (← / →)</strong> — 원래 후보 구간이 이전·다음 해로 이어지는 구간입니다.
              </li>
              <li class="legend-item">
                <span class="clip-sample"></span>
                <strong>조회 경계 잘림 (◀ / ▶ · 노란 점선)</strong> — 조회 시작 전부터 진행 중이거나 조회 종료 후에도 계속 진행되는 구간이며, 화면 끝이 실제 진입·이탈 시점은 아닙니다.
              </li>
              <li class="legend-item">
                <span class="schedule-sample"></span>
                <strong>회사 정기인사 일정</strong> — 확인된 사전 일정을 입력한 경우에만 점성술 후보와 별도 행·카드로 표시합니다.
              </li>
              <li class="legend-item muted">
                ※ 필터는 화면 표시만 바꾸며, JSON 다운로드는 항상 전체 계산 결과를 포함합니다.
              </li>
            </ul>
          </details>
        </div>
      </section>

      <!-- Conditional B4 Sensitivity Panel -->
      <section id="sensitivity-card" class="card hidden">
        <h2>출생시각 오차 비교 (이른 경우 · 입력 시각 · 늦은 경우)</h2>
        <details id="det-sensitivity" open>
          <summary id="sensitivity-summary">출생시각 오차 비교 패널 접기 / 펼치기</summary>
          <div id="sensitivity-body"></div>
        </details>
      </section>

      <!-- 3. BELOW TIMELINE: Natal Chart + Plain-text Reading Table + Calculation Evidence -->
      <section class="card" id="chart-evidence-card">
        <h2>출생차트와 계산 근거</h2>

        <div class="chart-reading-grid">
          <div class="chart-pane">
            <div class="chart-pane-actions">
              <button type="button" id="btn-zoom-chart">차트 확대 보기</button>
            </div>
            <div id="chart-container" class="svg-wrap"></div>
          </div>

          <div class="reading-pane">
            <h3>출생차트 판독표 (Placidus)</h3>
            <div id="reading-table-html"></div>
          </div>
        </div>

        <details id="det-evidence">
          <summary>MC · 10하우스 천체 · 전통 주인 근거 보기</summary>
          <div id="evidence-body" class="table-wrap"></div>
        </details>
        <details id="det-timing">
          <summary>직업 시기표 전체 보기 (<span id="timing-count">0</span>건)</summary>
          <div id="timing-body" class="table-wrap"></div>
        </details>
        <details id="det-compare">
          <summary>True Solar Arc vs Naibod Solar Arc 나란히 비교 (<span id="compare-count">0</span>건)</summary>
          <div id="compare-body" class="table-wrap"></div>
        </details>
      </section>
    </div>
  </div>

  <!-- Zoomable Chart Modal -->
  <div id="chart-zoom-modal" class="zoom-modal hidden" role="dialog" aria-modal="true" aria-label="출생차트 확대 보기">
    <div class="zoom-modal-bar">
      <strong>원형 출생차트 확대 보기</strong>
      <div class="zoom-controls">
        <button type="button" class="zoom-level-btn" data-scale="1">100%</button>
        <button type="button" class="zoom-level-btn" data-scale="1.5">150%</button>
        <button type="button" class="zoom-level-btn" data-scale="2">200%</button>
        <button type="button" id="btn-close-zoom" class="primary">닫기</button>
      </div>
    </div>
    <div class="zoom-stage">
      <div id="zoom-svg-host" class="zoom-inner"></div>
    </div>
  </div>

  <script>
    let currentPayload = null;
    let activeYear = null;
    let activeMonthKey = null;
    let selectedEventId = null;
    let expandedMobileEventIds = new Set();
    let mobileHorizExpanded = false;
    let evaluateJobChange = false;
    let evaluateRetirement = false;
    let evaluateIncomeEvent = false;

    const ADVANCED_FIELDS = new Set([
      "birth_tz", "query_tz", "natal_orb", "timing_orb", "fold", "schedule_periods", "time_offset_minutes"
    ]);

    const TECH_META = [
      { key: "true_solar_arc", label: "True Solar Arc", sub: "태양 실제 진행호", color: "var(--true-sa)" },
      { key: "naibod_solar_arc", label: "Naibod Solar Arc", sub: "평균 진행호 (0.9856°/년)", color: "var(--naibod-sa)" },
      { key: "secondary_progressed_moon", label: "이차 진행 달", sub: "1일=1년 진행 달", color: "var(--sp-moon)" }
    ];

    const ASPECT_KO = {
      conjunction: "합 (0°)",
      sextile: "육각 (60°)",
      square: "사각 (90°)",
      trine: "삼각 (120°)",
      opposition: "충 (180°)"
    };

    const BODY_KO = {
      sun: "태양", moon: "달", mercury: "수성", venus: "금성", mars: "화성",
      jupiter: "목성", saturn: "토성", uranus: "천왕성", neptune: "해왕성", pluto: "명왕성",
      asc: "ASC", mc: "MC"
    };

    function escapeHtml(text) {
      return String(text ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
    }

    function isMobileViewport() {
      return window.innerWidth <= 768;
    }

    function clearErrors() {
      document.querySelectorAll(".field").forEach(el => el.classList.remove("has-error"));
      document.querySelectorAll(".field-error").forEach(el => el.textContent = "");
      const ge = document.getElementById("global-error");
      ge.style.display = "none";
      ge.textContent = "";
      const lb = document.getElementById("limitation-box");
      lb.style.display = "none";
      lb.innerHTML = "";
    }

    function showLimitationNotice(limitation) {
      if (!limitation) return;
      const lb = document.getElementById("limitation-box");
      lb.innerHTML = `
        <h3>${escapeHtml(limitation.title || "계산 제한 안내")}</h3>
        <p><strong>원인:</strong> ${escapeHtml(limitation.reason || "")}</p>
        <p><strong>계산 불가 범위:</strong> ${escapeHtml(limitation.omitted_scope || "")}</p>
        <p><strong>확인 안내:</strong> ${escapeHtml(limitation.action_guidance || "")}</p>
      `;
      lb.style.display = "block";
    }

    function showFieldErrors(fieldErrors, fallbackMessage) {
      let shown = false;
      let hasAdvError = false;
      for (const [k, msg] of Object.entries(fieldErrors || {})) {
        if (ADVANCED_FIELDS.has(k)) hasAdvError = true;
        const wrap = document.getElementById("wrap-" + k);
        const errEl = document.getElementById("err-" + k);
        if (wrap && errEl) {
          wrap.classList.add("has-error");
          errEl.textContent = msg;
          shown = true;
        }
      }
      if (hasAdvError) {
        document.getElementById("advanced-settings").open = true;
      }
      if (!shown || (fieldErrors && fieldErrors.form)) {
        const ge = document.getElementById("global-error");
        ge.textContent = (fieldErrors && fieldErrors.form) || fallbackMessage || "입력값을 확인해 주세요.";
        ge.style.display = "block";
      }
    }

    function setMobileFormCollapsed(collapsed) {
      const panel = document.getElementById("input-form-panel");
      const bar = document.getElementById("input-collapsed-bar");
      if (collapsed && isMobileViewport() && currentPayload) {
        panel.classList.add("mobile-collapsed");
        bar.classList.remove("hidden");
      } else {
        panel.classList.remove("mobile-collapsed");
        bar.classList.add("hidden");
      }
    }

    function updateIncomeReferenceDateFields(clearInactive) {
      const eventType = document.getElementById("income-event-type").value;
      const isSalaryIncrease = eventType === "연봉 인상";
      const isBonusPayment = eventType === "성과급 지급";
      const raiseField = document.getElementById("income-raise-date-field");
      const bonusField = document.getElementById("income-bonus-date-field");
      const raiseInput = document.getElementById("income-raise-effective");
      const bonusInput = document.getElementById("income-bonus-paid");

      raiseField.classList.toggle("hidden", !isSalaryIncrease);
      bonusField.classList.toggle("hidden", !isBonusPayment);
      if (clearInactive) {
        if (!isSalaryIncrease) raiseInput.value = "";
        if (!isBonusPayment) bonusInput.value = "";
      }
    }

    function hideStaleResults() {
      currentPayload = null;
      selectedEventId = null;
      expandedMobileEventIds = new Set();
      document.getElementById("results-root").classList.add("hidden");
      document.getElementById("sensitivity-card").classList.add("hidden");
      document.getElementById("btn-download-json").classList.add("hidden");
      document.getElementById("stale-notice").style.display = "none";
      setMobileFormCollapsed(false);
    }

    function getEnabledTechs() {
      const enabled = new Set();
      document.querySelectorAll(".tech-toggle").forEach(cb => {
        if (cb.checked) enabled.add(cb.dataset.tech);
      });
      return enabled;
    }

    function downloadFullReportJson() {
      if (!currentPayload) return;
      const blob = new Blob(
        [JSON.stringify(currentPayload.report_json, null, 2)],
        { type: "application/json;charset=utf-8" }
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const s = currentPayload.report_json.settings;
      a.download = `career_report_${s.query_start_date}_${s.query_end_date}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    }

    function renderQuerySummaryBar() {
      const s = currentPayload.report_json.settings;
      const cnt = currentPayload.report_json.career_timing.counts;
      document.getElementById("collapsed-summary-text").textContent = "조회 조건 적용됨";
      document.getElementById("query-summary-bar").innerHTML = `
        <div><strong>조회 기간:</strong> ${escapeHtml(s.query_start_date)} ~ ${escapeHtml(s.query_end_date)} (${escapeHtml(s.query_timezone)})</div>
        <div><strong>전체 후보:</strong> ${cnt.total}건</div>
      `;
    }

    function renderYearNav() {
      const nav = document.getElementById("year-nav");
      nav.innerHTML = "";
      const years = currentPayload.calendar.years;
      const idx = years.indexOf(activeYear);

      const prevBtn = document.createElement("button");
      prevBtn.type = "button";
      prevBtn.className = "year-btn";
      prevBtn.textContent = "◀ 이전 해";
      prevBtn.disabled = idx <= 0;
      prevBtn.onclick = () => { activeYear = years[idx - 1]; renderYearNav(); renderTimeline(); };
      nav.appendChild(prevBtn);

      years.forEach(yr => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "year-btn" + (yr === activeYear ? " active" : "");
        b.textContent = `${yr}년`;
        b.onclick = () => { activeYear = yr; renderYearNav(); renderTimeline(); };
        nav.appendChild(b);
      });

      const nextBtn = document.createElement("button");
      nextBtn.type = "button";
      nextBtn.className = "year-btn";
      nextBtn.textContent = "다음 해 ▶";
      nextBtn.disabled = idx >= years.length - 1;
      nextBtn.onclick = () => { activeYear = years[idx + 1]; renderYearNav(); renderTimeline(); };
      nav.appendChild(nextBtn);
    }

    function renderEventDetail(eventId) {
      selectedEventId = eventId;
      const box = document.getElementById("event-detail");
      const ev = currentPayload.calendar.events_by_id[String(eventId)];
      if (!ev) return;

      const tz = currentPayload.calendar.query_timezone;
      const badges = [];
      if (ev.clipped_start) badges.push('<span class="badge warn">조회 시작 전부터 진행 중</span>');
      if (ev.clipped_end) badges.push('<span class="badge warn">조회 종료 후에도 계속 진행</span>');
      if (!ev.has_exact_in_query) badges.push('<span class="badge warn">조회 기간 내 정확각 없음</span>');

      const orbEntryText = ev.clipped_start
        ? "조회 시작 전부터 진행 중 (실제 진입 시점 아님)"
        : (ev.orb_entry_display ? escapeHtml(ev.orb_entry_display) : "-");
      const orbExitText = ev.clipped_end
        ? "조회 종료 후에도 계속 진행 (실제 이탈 시점 아님)"
        : (ev.orb_exit_display ? escapeHtml(ev.orb_exit_display) : "-");

      const boundaryNote = (ev.clipped_start || ev.clipped_end)
        ? '<div class="sens-col-sub" style="margin-top:8px;">※ 조회 경계에서 잘린 끝은 조회 범위의 경계이며 실제 오브 진입·이탈 시점이 아닙니다.</div>'
        : "";

      box.innerHTML = `
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
          <strong>선택한 후보 상세</strong>
          <span class="tech-pill ${escapeHtml(ev.technique)}">${escapeHtml(ev.technique_label)}</span>
          ${badges.join(" ")}
        </div>
        <div class="detail-grid">
          <div><span class="detail-label">후보 기간:</span>${escapeHtml(ev.candidate_period_text)}</div>
          <div><span class="detail-label">정확각 (${escapeHtml(tz)}):</span><strong>${escapeHtml(ev.exact_status_text)}</strong></div>
          <div><span class="detail-label">천체 · 대상점:</span>${escapeHtml(ev.progressed_body)} → ${escapeHtml(ev.natal_body)} · ${escapeHtml(ev.aspect_label)} (오브 ±${ev.orb_deg}°)</div>
          <div><span class="detail-label">계산 근거:</span>${escapeHtml(ev.selection_reasons.join(" + "))}</div>
          <div><span class="detail-label">오브 진입:</span>${orbEntryText}</div>
          <div><span class="detail-label">오브 이탈:</span>${orbExitText}</div>
        </div>
        ${boundaryNote}
        <div class="sens-col-sub" style="margin-top:8px;">정확각은 설정한 각도가 정확히 성립하는 시점입니다. 승진이나 발령의 예정일로 해석하지 않습니다.</div>
      `;
      renderTimeline();
    }

    function formatExactForCard(ev, mv) {
      if (!ev.has_exact_in_query || !ev.exact_query_tz) {
        return "조회 기간 내 정확각 없음";
      }
      const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(ev.exact_query_tz);
      if (!match) return escapeHtml(ev.exact_status_text);
      const exactYear = Number(match[1]);
      const exactMonth = Number(match[2]);
      const exactDay = Number(match[3]);
      const exactTime = `${match[4]}:${match[5]}`;
      const exactMonthKey = `${match[1]}-${match[2]}`;
      if (exactMonthKey === mv.key) {
        return `정확각 · ${exactMonth}월 ${exactDay}일 ${exactTime}`;
      }
      const yearText = exactYear !== mv.year ? `${exactYear}년 ` : "";
      return `다른 달의 정확각 · ${yearText}${exactMonth}월 ${exactDay}일 ${exactTime}`;
    }

    function renderMobileMonthlyView() {
      const cal = currentPayload.calendar;
      const months = cal.months_index || [];
      const selectEl = document.getElementById("month-select");
      const listEl = document.getElementById("mobile-month-list");
      const enabled = getEnabledTechs();
      const tz = cal.query_timezone;

      if (!months.length) {
        listEl.innerHTML = "";
        return;
      }
      if (!activeMonthKey || !cal.month_views[activeMonthKey]) {
        activeMonthKey = months[0];
      }

      const curIdx = months.indexOf(activeMonthKey);
      document.getElementById("btn-prev-month").disabled = curIdx <= 0;
      document.getElementById("btn-next-month").disabled = curIdx >= months.length - 1;

      selectEl.innerHTML = months.map(mk => {
        const mv = cal.month_views[mk];
        const visibleCnt = mv.items.filter(it => enabled.has(it.technique)).length;
        return `<option value="${mk}" ${mk === activeMonthKey ? "selected" : ""}>${escapeHtml(mv.label)} (${visibleCnt}건)</option>`;
      }).join("");

      const mv = cal.month_views[activeMonthKey];
      const visibleItems = mv.items.filter(it => enabled.has(it.technique));
      const schedItems = mv.schedule_items || [];
      const totalEvents = currentPayload.report_json.career_timing.counts.total;

      const cardsHtml = [];

      schedItems.forEach(sc => {
        cardsHtml.push(`
          <div class="m-card schedule-card" data-mobile-schedule="1">
            <div class="m-card-head">
              <span class="tech-pill company_schedule">회사 정기인사 일정</span>
              <span class="badge">사전 확인 일정</span>
            </div>
            <div class="m-card-row" style="margin-top:6px;">
              <span class="m-row-tag">일정 기간</span>
              <strong>${escapeHtml(sc.label)}</strong>
            </div>
          </div>
        `);
      });

      visibleItems.forEach(item => {
        const ev = cal.events_by_id[String(item.event_id)];
        const isOpen = expandedMobileEventIds.has(item.event_id);
        let ongoingBadge = "";
        if (ev.clipped_start && mv.key === months[0]) {
          ongoingBadge = '<span class="badge warn">조회 시작 전부터 진행 중</span>';
        } else if (item.is_ongoing_from_prev_month) {
          ongoingBadge = '<span class="badge">이전 달부터 진행 중</span>';
        }
        const exactText = formatExactForCard(ev, mv);
        const orbEntryText = ev.clipped_start
          ? "조회 시작 전부터 진행 중 (실제 진입 시점 아님)"
          : (ev.orb_entry_display ? escapeHtml(ev.orb_entry_display) : "-");
        const orbExitText = ev.clipped_end
          ? "조회 종료 후에도 계속 진행 (실제 이탈 시점 아님)"
          : (ev.orb_exit_display ? escapeHtml(ev.orb_exit_display) : "-");

        const bodyHtml = isOpen ? `
          <div class="m-card-body">
            <div class="m-detail-block">
              <h4>1. 날짜 (${escapeHtml(tz)} 기준)</h4>
              <div><strong>후보 기간:</strong> ${escapeHtml(ev.candidate_period_text)}</div>
              <div><strong>정확각:</strong> ${escapeHtml(exactText)}</div>
              <div class="sens-col-sub">오브 진입: ${orbEntryText}</div>
              <div class="sens-col-sub">오브 이탈: ${orbExitText}</div>
              <div class="sens-col-sub">조회 범위 내 관찰: ${escapeHtml(ev.observed_start_display)} ~ ${escapeHtml(ev.observed_end_display)}</div>
            </div>
            <div class="m-detail-block">
              <h4>2. 기법</h4>
              <div style="margin-bottom:4px;"><span class="tech-pill ${escapeHtml(ev.technique)}">${escapeHtml(ev.technique_label)}</span></div>
              <div><strong>천체 · 대상점:</strong> ${escapeHtml(ev.progressed_body)} → ${escapeHtml(ev.natal_body)}</div>
              <div><strong>각 종류 · 오브:</strong> ${escapeHtml(ev.aspect_label)} · 방향 ${ev.directed_angle_deg}° (오브 ±${ev.orb_deg}°)</div>
            </div>
            <div class="m-detail-block">
              <h4>3. 계산 근거</h4>
              <div><strong>선택 근거:</strong> ${escapeHtml(ev.selection_reasons.join(" + "))}</div>
              <div class="sens-col-sub" style="margin-top:4px;">정확각은 설정한 각도가 정확히 성립하는 시점입니다. 승진이나 발령의 예정일로 해석하지 않습니다.</div>
            </div>
          </div>
        ` : "";

        cardsHtml.push(`
          <div class="m-card" data-mobile-event-id="${ev.id}">
            <button type="button" class="m-card-btn" data-toggle-mobile-card="${ev.id}" aria-expanded="${isOpen ? "true" : "false"}">
              <div class="m-card-head">
                ${ongoingBadge}
                <span class="muted" style="font-weight:700;">${isOpen ? "접기 ▴" : "상세 ▾"}</span>
              </div>
              <div class="m-card-row">
                <span class="m-row-tag">후보 기간</span>
                <span>${escapeHtml(ev.candidate_period_text)}</span>
              </div>
              <div class="m-card-row">
                <span class="m-row-tag">정확각</span>
                <strong>${escapeHtml(exactText)}</strong>
              </div>
              <div class="m-card-row">
                <span class="m-row-tag">대상 · 기법</span>
                <span>${escapeHtml(ev.progressed_body)} → ${escapeHtml(ev.natal_body)} · ${escapeHtml(ev.aspect_label)} · ${escapeHtml(ev.technique_label)}</span>
              </div>
            </button>
            ${bodyHtml}
          </div>
        `);
      });

      if (!cardsHtml.length) {
        if (totalEvents === 0) {
          listEl.innerHTML = "";
        } else if (enabled.size === 0) {
          listEl.innerHTML = '<div class="empty-notice" style="margin:0;">표시 중인 기법이 없습니다. 상단 필터에서 확인할 기법을 선택해 주세요.</div>';
        } else {
          listEl.innerHTML = `<div class="empty-notice" style="margin:0;"><strong>${escapeHtml(mv.label)}에는 표시할 후보 구간이 없습니다.</strong> 이전·다음 달 버튼이나 월 선택 목록에서 다른 달을 확인해 보세요.</div>`;
        }
      } else {
        listEl.innerHTML = cardsHtml.join("");
        listEl.querySelectorAll("[data-toggle-mobile-card]").forEach(btn => {
          btn.addEventListener("click", () => {
            const eid = Number(btn.dataset.toggleMobileCard);
            if (expandedMobileEventIds.has(eid)) {
              expandedMobileEventIds.delete(eid);
            } else {
              expandedMobileEventIds.add(eid);
            }
            renderMobileMonthlyView();
          });
        });
      }
    }

    function renderTimeline() {
      const container = document.getElementById("timeline-container");
      const emptyBox = document.getElementById("empty-timeline-notice");
      const view = currentPayload.calendar.year_views[String(activeYear)];
      const enabled = getEnabledTechs();
      const tz = currentPayload.calendar.query_timezone;
      const totalEvents = currentPayload.report_json.career_timing.counts.total;

      if (totalEvents === 0) {
        emptyBox.innerHTML =
          '<strong>선택한 조회 기간에 표시할 후보 구간이 없습니다.</strong>' +
          '<div class="sens-col-sub" style="margin-top:4px;">설정한 조회 기간과 오브 범위 안에서 조건에 해당하는 점성술 후보 구간이 계산되지 않았습니다. 승진이나 발령 여부를 판정하는 의미가 아닙니다.</div>';
        emptyBox.classList.remove("hidden");
      } else if (enabled.size === 0) {
        emptyBox.innerHTML = '<strong>표시 중인 기법이 없습니다.</strong> 상단 체크박스에서 확인할 기법을 선택해 주세요.';
        emptyBox.classList.remove("hidden");
      } else {
        emptyBox.classList.add("hidden");
        emptyBox.innerHTML = "";
      }

      let html = `
        <div class="month-header">
          <div class="row-title">${view.year}년 (${escapeHtml(tz)})</div>
          <div class="month-track">
            ${view.months.map(m =>
              `<div class="month-cell" style="left:${m.left_pct}%;width:${m.width_pct}%;">${m.label}</div>`
            ).join("")}
          </div>
        </div>
      `;

      const gridLinesHtml = view.months.map(m =>
        `<div class="grid-line" style="left:${m.left_pct}%;"></div>`
      ).join("");

      const outShadeParts = [];
      if (view.query_left_pct > 0.01) {
        outShadeParts.push(`<div class="out-of-query" style="left:0%;width:${view.query_left_pct}%;"></div>`);
      }
      const rightEdge = view.query_left_pct + view.query_width_pct;
      if (rightEdge < 99.99) {
        outShadeParts.push(`<div class="out-of-query" style="left:${rightEdge}%;width:${100 - rightEdge}%;"></div>`);
      }
      const outShadeHtml = outShadeParts.join("");

      TECH_META.forEach(tm => {
        if (!enabled.has(tm.key)) return;
        const segs = view.rows[tm.key] || [];
        const lanes = view.lane_counts[tm.key] || 1;
        const trackHeight = Math.max(50, lanes * 30 + 18);

        const barsHtml = segs.map(seg => {
          const topPx = 11 + seg.lane * 30;
          const classes = ["bar", tm.key];
          if (seg.clipped_start) classes.push("clipped-left");
          else if (seg.continues_from_prev_year) classes.push("continues-left");
          if (seg.clipped_end) classes.push("clipped-right");
          else if (seg.continues_to_next_year) classes.push("continues-right");
          if (selectedEventId === seg.event_id) classes.push("selected");
          const prefix = seg.clipped_start ? "◀ " : (seg.continues_from_prev_year ? "← " : "");
          const suffix = seg.clipped_end ? " ▶" : (seg.continues_to_next_year ? " →" : "");
          const markerHtml = seg.exact_in_year
            ? `<div class="exact-marker" data-event-id="${seg.event_id}" title="정확각 마커 (클릭하여 상세 보기)" style="left:${seg.exact_pct}%;top:${topPx + 12}px;"></div>`
            : "";
          const noExactHint = seg.has_exact_in_query ? "" : " · 조회 기간 내 정확각 없음";
          const barNoExactTag = seg.has_exact_in_query ? "" : " (정확각 없음)";
          return `
            <div class="${classes.join(" ")}" data-event-id="${seg.event_id}"
                 title="${escapeHtml(seg.label + noExactHint)} (클릭하여 상세 보기)"
                 style="left:${seg.left_pct}%;width:${seg.width_pct}%;top:${topPx}px;">
              ${escapeHtml(prefix + seg.label + barNoExactTag + suffix)}
            </div>
            ${markerHtml}
          `;
        }).join("");

        html += `
          <div class="tech-row" data-tech-row="${tm.key}">
            <div class="row-title">
              <span>${escapeHtml(tm.label)}</span>
              <span class="row-sub">${escapeHtml(tm.sub)} (${segs.length}건)</span>
            </div>
            <div class="track" style="height:${trackHeight}px;">
              ${outShadeHtml}
              ${gridLinesHtml}
              ${barsHtml}
            </div>
          </div>
        `;
      });

      if (currentPayload.calendar.has_company_schedule) {
        const sSegs = view.schedule_segments || [];
        const sHtml = sSegs.map(s => `
          <div class="bar schedule-bar" title="회사 정기인사 일정: ${escapeHtml(s.label)}"
               style="left:${s.left_pct}%;width:${s.width_pct}%;top:12px;">
            ${escapeHtml(s.label)}
          </div>
        `).join("");
        html += `
          <div class="tech-row" data-tech-row="company_schedule">
            <div class="row-title">
              <span>회사 정기인사 일정</span>
              <span class="row-sub">확인된 사전 일정 (${sSegs.length}건)</span>
            </div>
            <div class="track" style="height:50px;">
              ${outShadeHtml}
              ${gridLinesHtml}
              ${sHtml}
            </div>
          </div>
        `;
      }

      container.innerHTML = html;
      container.querySelectorAll("[data-event-id]").forEach(el => {
        el.addEventListener("click", (e) => {
          e.stopPropagation();
          renderEventDetail(Number(el.dataset.eventId));
        });
      });

      renderMobileMonthlyView();
    }

    function renderReadingTableHtml() {
      const rt = currentPayload.natal_reading;
      const asc = rt.angles.find(a => a.name === "asc");
      const mc = rt.angles.find(a => a.name === "mc");
      const placementsHtml = rt.placements.map(p =>
        `<li><strong>${escapeHtml(BODY_KO[p.name] || p.name)} (${escapeHtml(p.name)})</strong>: ${p.longitude_deg.toFixed(3)}° · ${escapeHtml(p.sign_ko)} ${p.degree_in_sign.toFixed(2)}° · ${p.house}H</li>`
      ).join("");
      const cuspsHtml = rt.cusps.map(c =>
        `<div><strong>${c.house}H</strong> ${c.longitude_deg.toFixed(3)}°</div>`
      ).join("");
      const aspectsHtml = rt.aspects.length
        ? rt.aspects.map(a =>
            `<li>${escapeHtml(a.body_a)} ↔ ${escapeHtml(a.body_b)}: ${ASPECT_KO[a.aspect_name] || escapeHtml(a.aspect_name)} (오브 ${a.orb_deg.toFixed(3)}°)</li>`
          ).join("")
        : "<li>설정 오브 내 출생 애스펙트 없음</li>";

      document.getElementById("reading-table-html").innerHTML = `
        <div class="reading-section">
          <h4>핵심 앵글 (ASC · MC)</h4>
          <ul class="reading-list">
            <li><strong>ASC:</strong> ${asc.longitude_deg.toFixed(3)}° (${escapeHtml(asc.sign_ko)} ${asc.degree_in_sign.toFixed(2)}°)</li>
            <li><strong>MC:</strong> ${mc.longitude_deg.toFixed(3)}° (${escapeHtml(mc.sign_ko)} ${mc.degree_in_sign.toFixed(2)}°)</li>
          </ul>
        </div>
        <div class="reading-section">
          <h4>천체 배치 (10개)</h4>
          <ul class="reading-list">${placementsHtml}</ul>
        </div>
        <div class="reading-section">
          <h4>Placidus 12하우스 커스프</h4>
          <div class="cusp-grid">${cuspsHtml}</div>
        </div>
        <div class="reading-section">
          <h4>출생 애스펙트 (≤ ${rt.max_orb_deg}°, ${rt.aspects.length}건)</h4>
          <ul class="reading-list">${aspectsHtml}</ul>
        </div>
      `;
    }

    function renderEvidencePanels() {
      const rep = currentPayload.report_json;
      const evd = rep.career_natal_evidence;
      const planetsStr = evd.tenth_house_planets.length
        ? evd.tenth_house_planets.map(p => `${p.name} (${p.sign_ko} ${p.degree_in_sign.toFixed(4)}°, ${p.house}H)`).join(", ")
        : "(없음 / 비어 있음)";
      const mcAsps = evd.mc_aspects.length
        ? evd.mc_aspects.map(a => `<li>mc ↔ ${escapeHtml(a.other_body)} (${escapeHtml(a.other_body_sign_ko)}, ${a.other_body_house ?? "-"}H): ${ASPECT_KO[a.aspect_name] || a.aspect_name}, orb ${a.orb_deg.toFixed(4)}°</li>`).join("")
        : "<li>없음</li>";
      const rulerAsps = evd.tenth_house_ruler_aspects.length
        ? evd.tenth_house_ruler_aspects.map(a => `<li>${escapeHtml(evd.tenth_house_ruler.name)} ↔ ${escapeHtml(a.other_body)} (${escapeHtml(a.other_body_sign_ko)}, ${a.other_body_house ?? "-"}H): ${ASPECT_KO[a.aspect_name] || a.aspect_name}, orb ${a.orb_deg.toFixed(4)}°</li>`).join("")
        : "<li>없음</li>";

      document.getElementById("evidence-body").innerHTML = `
        <table>
          <tr><th>MC</th><td>${evd.mc.longitude_deg.toFixed(6)}° (${escapeHtml(evd.mc.sign)} / ${escapeHtml(evd.mc.sign_ko)} ${evd.mc.degree_in_sign.toFixed(6)}°)</td></tr>
          <tr><th>10하우스 천체</th><td>${escapeHtml(planetsStr)}</td></tr>
          <tr><th>10하우스 전통 주인 (${escapeHtml(evd.rulership_system)})</th><td>${escapeHtml(evd.tenth_house_ruler.name)} (${escapeHtml(evd.tenth_house_ruler.sign_ko)} ${evd.tenth_house_ruler.degree_in_sign.toFixed(6)}°, ${evd.tenth_house_ruler.house}H)</td></tr>
          <tr><th>MC 출생 애스펙트 (≤ ${evd.max_orb_deg}°)</th><td><ul style="margin:0;padding-left:18px;">${mcAsps}</ul></td></tr>
          <tr><th>주인 행성 출생 애스펙트 (≤ ${evd.max_orb_deg}°)</th><td><ul style="margin:0;padding-left:18px;">${rulerAsps}</ul></td></tr>
        </table>
      `;

      const events = Object.values(currentPayload.calendar.events_by_id);
      document.getElementById("timing-count").textContent = String(events.length);
      document.getElementById("timing-body").innerHTML = events.length
        ? `
        <table>
          <thead>
            <tr>
              <th>#</th><th>기법</th><th>진행→출생</th><th>각 (방향)</th><th>선택 근거</th>
              <th>후보 기간</th><th>정확각</th><th>관찰 기간 (조회 범위 내)</th>
            </tr>
          </thead>
          <tbody>
            ${events.map(ev => `
              <tr>
                <td>${ev.id}</td>
                <td>${escapeHtml(ev.technique_label)}</td>
                <td>${escapeHtml(ev.progressed_body)} → ${escapeHtml(ev.natal_body)}</td>
                <td>${escapeHtml(ev.aspect_label)} (${ev.directed_angle_deg}°)</td>
                <td>${escapeHtml(ev.selection_reasons.join(" + "))}</td>
                <td>${escapeHtml(ev.candidate_period_text)}</td>
                <td>${escapeHtml(ev.exact_status_text)}</td>
                <td>${escapeHtml(ev.observed_start_display)} ~ ${escapeHtml(ev.observed_end_display)}</td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      `
        : '<p class="sens-col-sub" style="margin:10px 0 4px;">선택한 조회 기간에 표시할 후보 구간이 없습니다.</p>';

      const cmps = rep.career_timing.solar_arc_comparisons;
      document.getElementById("compare-count").textContent = String(cmps.length);
      document.getElementById("compare-body").innerHTML = cmps.length
        ? `
        <table>
          <thead>
            <tr>
              <th>진행→출생</th><th>각 (방향)</th><th>선택 근거</th>
              <th>True 정확각</th><th>Naibod 정확각</th><th>차이 Δ(N-T)</th>
            </tr>
          </thead>
          <tbody>
            ${cmps.map(c => `
              <tr>
                <td>${escapeHtml(c.progressed_body)} → ${escapeHtml(c.natal_body)}</td>
                <td>${ASPECT_KO[c.aspect_name] || escapeHtml(c.aspect_name)} (${c.directed_angle_deg}°)</td>
                <td>${escapeHtml(c.selection_reasons.join(" + "))}</td>
                <td>${c.true_event ? escapeHtml(c.true_event.actual_boundaries.exact_query_tz ? c.true_event.actual_boundaries.exact_query_tz.slice(0, 16).replace("T", " ") : "조회 기간 내 정확각 없음") : "-"}</td>
                <td>${c.naibod_event ? escapeHtml(c.naibod_event.actual_boundaries.exact_query_tz ? c.naibod_event.actual_boundaries.exact_query_tz.slice(0, 16).replace("T", " ") : "조회 기간 내 정확각 없음") : "-"}</td>
                <td>${c.exact_diff_days !== null ? (c.exact_diff_days >= 0 ? "+" : "") + c.exact_diff_days.toFixed(1) + "일" : "-"}</td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      `
        : '<p class="sens-col-sub" style="margin:10px 0 4px;">선택한 조회 기간에 표시할 후보 구간이 없습니다.</p>';
    }

    function formatSignedDeg(deg) {
      if (deg === null || deg === undefined) return "-";
      const sign = deg >= 0 ? "+" : "";
      return `${sign}${deg.toFixed(3)}°`;
    }

    function renderSensitivityPanel() {
      const card = document.getElementById("sensitivity-card");
      const body = document.getElementById("sensitivity-body");
      const summary = document.getElementById("sensitivity-summary");
      const sens = currentPayload ? currentPayload.time_sensitivity : null;

      if (!sens || !sens.enabled) {
        card.classList.add("hidden");
        body.innerHTML = "";
        return;
      }

      card.classList.remove("hidden");
      summary.textContent = `출생시각 ±${sens.offset_minutes}분 비교 패널 (${sens.birth_timezone} → 조회 ${sens.query_timezone})`;

      const badges = [];
      const ch = sens.change_highlights || {};
      if (ch.asc_sign_changed) badges.push('<span class="badge changed">ASC 별자리 변경</span>');
      if (ch.mc_sign_changed) badges.push('<span class="badge changed">MC/10H 별자리 변경</span>');
      if (ch.tenth_house_planets_changed) badges.push('<span class="badge changed">10하우스 천체 변경</span>');
      if (ch.tenth_house_ruler_changed) badges.push('<span class="badge changed">10하우스 전통 주인 변경</span>');
      if (ch.candidate_dates_changed) badges.push('<span class="badge warn">후보일 변경</span>');
      if (sens.has_unavailable_column) badges.push('<span class="badge unavailable">일부 시각 계산 불가</span>');

      const cols = sens.columns;

      function renderAngleCell(col, fieldKey, signChanged) {
        if (col.status !== "ok") return '<span class="badge unavailable">계산 불가</span>';
        const a = col[fieldKey];
        const deltaHtml = col.key === "center"
          ? '<span class="sens-col-sub">(기준)</span>'
          : `<span class="sens-col-sub">Δ ${formatSignedDeg(a.delta_from_center_deg)}</span>`;
        const chBadge = signChanged ? '<span class="badge changed">별자리 변경</span>' : "";
        return `
          <div><strong>${a.longitude_deg.toFixed(3)}°</strong> (${escapeHtml(a.sign_ko)} ${a.degree_in_sign.toFixed(2)}°) ${chBadge}</div>
          ${deltaHtml}
        `;
      }

      function renderTechCell(col, techKey) {
        const t = col.techniques[techKey];
        if (col.status !== "ok" || !t || t.status !== "ok") {
          const lim = col.limitation || {};
          return `
            <div class="sens-unavailable-box">
              <strong>계산 불가</strong> (0일로 집계하지 않음)<br/>
              ${escapeHtml(lim.reason || "계산 제한으로 결과를 산출할 수 없습니다.")}
            </div>
          `;
        }
        const ratioText = sens.total_query_days
          ? `조회 기간 중 후보일 비율 ${((t.candidate_days / sens.total_query_days) * 100).toFixed(1)}% (${t.candidate_days}/${sens.total_query_days}일)`
          : "";
        const diffLine = col.key === "center"
          ? `<div class="sens-col-sub">${ratioText} · 이벤트 ${t.event_count}건</div>`
          : `
            <div class="sens-col-sub">${ratioText}</div>
            <div class="sens-col-sub">
              공통 ${t.common_days}일 ·
              <span class="diff-added">추가 +${t.added_days}일</span> ·
              <span class="diff-dropped">빠짐 -${t.dropped_days}일</span>
            </div>
            ${t.added_spans.length ? `<div class="sens-col-sub">추가: ${escapeHtml(t.added_spans.slice(0, 4).join(", "))}${t.added_spans.length > 4 ? " 외" : ""}</div>` : ""}
            ${t.dropped_spans.length ? `<div class="sens-col-sub">빠짐: ${escapeHtml(t.dropped_spans.slice(0, 4).join(", "))}${t.dropped_spans.length > 4 ? " 외" : ""}</div>` : ""}
          `;

        const evList = t.events.length
          ? `<ul class="sens-event-list">${t.events.map(ev => {
              const clipNote = (ev.clipped_start || ev.clipped_end) ? " (경계 잘림)" : "";
              return `
              <li>
                <strong>${escapeHtml(ev.progressed_body)}→${escapeHtml(ev.natal_body)}</strong>
                (${ASPECT_KO[ev.aspect_name] || escapeHtml(ev.aspect_name)})
                · 관찰 구간 ${escapeHtml(ev.observed_start_display.slice(0, 10))}~${escapeHtml(ev.observed_end_display.slice(0, 10))}${clipNote}
                · 정확각: <strong>${escapeHtml(ev.exact_status_text)}</strong>
              </li>
            `;
            }).join("")}</ul>`
          : '<div class="sens-col-sub">선택한 조회 기간에 표시할 후보 구간이 없습니다.</div>';

        return `<div><strong>${t.candidate_days}일</strong> (${t.event_count}건)</div>${diffLine}${evList}`;
      }

      const techRowsHtml = TECH_META.map(tm => `
        <tr>
          <th>${escapeHtml(tm.label)}<div class="sens-col-sub">후보일(${escapeHtml(sens.query_timezone)}) · 정확각</div></th>
          ${cols.map(col => `<td>${renderTechCell(col, tm.key)}</td>`).join("")}
        </tr>
      `).join("");

      body.innerHTML = `
        <div class="sensitivity-note">${escapeHtml(sens.disclaimer)}</div>
        ${badges.length ? `<div style="margin-bottom:10px;display:flex;flex-wrap:wrap;gap:6px;">${badges.join(" ")}</div>` : ""}
        <div class="table-wrap">
          <table class="sens-table">
            <thead>
              <tr>
                <th style="width:170px;">비교 항목</th>
                ${cols.map(col => `
                  <th>
                    ${escapeHtml(col.label)}
                    ${col.status !== "ok" ? '<span class="badge unavailable">계산 불가</span>' : ""}
                    <div class="sens-col-sub">${escapeHtml(col.local_datetime_display)} (${escapeHtml(col.utc_offset)})</div>
                    <div class="sens-col-sub">실제 분 차이: ${col.actual_delta_minutes >= 0 ? "+" : ""}${col.actual_delta_minutes}분</div>
                  </th>
                `).join("")}
              </tr>
            </thead>
            <tbody>
              <tr>
                <th>상태 / 제한 안내</th>
                ${cols.map(col => col.status === "ok"
                  ? `<td>정상 계산 (총 ${col.total_events}건)</td>`
                  : `<td><div class="sens-unavailable-box"><strong>${escapeHtml(col.limitation.title)}</strong><br/>원인: ${escapeHtml(col.limitation.reason)}<br/>누락 범위: ${escapeHtml(col.limitation.omitted_scope)}<br/>안내: ${escapeHtml(col.limitation.action_guidance)}</div></td>`
                ).join("")}
              </tr>
              <tr>
                <th>ASC (상승점)</th>
                ${cols.map(col => `<td>${renderAngleCell(col, "asc", col.changes_vs_center && col.changes_vs_center.asc_sign_changed)}</td>`).join("")}
              </tr>
              <tr>
                <th>MC / 10하우스 커스프</th>
                ${cols.map(col => `<td>${renderAngleCell(col, "mc", col.changes_vs_center && col.changes_vs_center.mc_sign_changed)}</td>`).join("")}
              </tr>
              <tr>
                <th>10하우스 천체</th>
                ${cols.map(col => {
                  if (col.status !== "ok") return '<td><span class="badge unavailable">계산 불가</span></td>';
                  const list = col.tenth_house_planets.length
                    ? col.tenth_house_planets.map(p => `${p.name} (${p.sign_ko} ${p.degree_in_sign.toFixed(2)}°)`).join(", ")
                    : "(없음 / 비어 있음)";
                  const badge = col.changes_vs_center.tenth_house_planets_changed ? ' <span class="badge changed">변경</span>' : "";
                  return `<td>${escapeHtml(list)}${badge}</td>`;
                }).join("")}
              </tr>
              <tr>
                <th>10하우스 전통 주인</th>
                ${cols.map(col => {
                  if (col.status !== "ok") return '<td><span class="badge unavailable">계산 불가</span></td>';
                  const r = col.tenth_house_ruler;
                  const badge = col.changes_vs_center.tenth_house_ruler_changed ? ' <span class="badge changed">변경</span>' : "";
                  return `<td><strong>${escapeHtml(r.name)}</strong> (${escapeHtml(r.sign_ko)} ${r.degree_in_sign.toFixed(2)}°, ${r.house}H)${badge}</td>`;
                }).join("")}
              </tr>
              ${techRowsHtml}
            </tbody>
          </table>
        </div>
      `;
    }

    // Event bindings
    const incomeEventType = document.getElementById("income-event-type");
    incomeEventType.addEventListener("change", () => updateIncomeReferenceDateFields(true));
    updateIncomeReferenceDateFields(false);

    document.getElementById("btn-edit-inputs").addEventListener("click", () => {
      setMobileFormCollapsed(false);
    });

    document.getElementById("btn-download-json").addEventListener("click", downloadFullReportJson);
    document.getElementById("btn-download-json-compact").addEventListener("click", downloadFullReportJson);

    document.getElementById("btn-prev-month").addEventListener("click", () => {
      if (!currentPayload) return;
      const ms = currentPayload.calendar.months_index;
      const idx = ms.indexOf(activeMonthKey);
      if (idx > 0) {
        activeMonthKey = ms[idx - 1];
        renderMobileMonthlyView();
      }
    });

    document.getElementById("btn-next-month").addEventListener("click", () => {
      if (!currentPayload) return;
      const ms = currentPayload.calendar.months_index;
      const idx = ms.indexOf(activeMonthKey);
      if (idx >= 0 && idx < ms.length - 1) {
        activeMonthKey = ms[idx + 1];
        renderMobileMonthlyView();
      }
    });

    document.getElementById("month-select").addEventListener("change", (e) => {
      activeMonthKey = e.target.value;
      renderMobileMonthlyView();
    });

    document.getElementById("btn-toggle-horiz-timeline").addEventListener("click", () => {
      mobileHorizExpanded = !mobileHorizExpanded;
      const dv = document.getElementById("desktop-timeline-view");
      dv.classList.toggle("mobile-expanded", mobileHorizExpanded);
      document.getElementById("btn-toggle-horiz-timeline").textContent = mobileHorizExpanded
        ? "가로 타임라인 접기"
        : "가로 타임라인 보기 (보조 보기)";
    });

    // Chart zoom modal
    function setZoomScale(scale) {
      const host = document.getElementById("zoom-svg-host");
      const svg = host.querySelector("svg");
      if (svg) {
        svg.style.width = `${Math.round(860 * scale)}px`;
        svg.style.maxWidth = "none";
        svg.style.height = "auto";
      }
    }

    document.getElementById("btn-zoom-chart").addEventListener("click", () => {
      if (!currentPayload) return;
      document.getElementById("zoom-svg-host").innerHTML = currentPayload.chart_svg;
      setZoomScale(isMobileViewport() ? 1.0 : 1.5);
      document.getElementById("chart-zoom-modal").classList.remove("hidden");
    });

    document.querySelectorAll(".zoom-level-btn").forEach(btn => {
      btn.addEventListener("click", () => setZoomScale(Number(btn.dataset.scale)));
    });

    document.getElementById("btn-close-zoom").addEventListener("click", () => {
      document.getElementById("chart-zoom-modal").classList.add("hidden");
    });

    document.getElementById("btn-seoul-preset").addEventListener("click", () => {
      document.getElementById("birth_date").value = "2000-01-01";
      document.getElementById("birth_time").value = "12:00";
      document.getElementById("lat").value = "37.5665";
      document.getElementById("lon").value = "126.9780";
      document.getElementById("birth_tz").value = "Asia/Seoul";
      document.getElementById("start_date").value = "2026-01-01";
      document.getElementById("end_date").value = "2029-12-31";
      document.getElementById("query_tz").value = "Asia/Seoul";
      document.getElementById("natal_orb").value = "3.0";
      document.getElementById("timing_orb").value = "0.5";
      document.getElementById("fold").value = "";
      document.getElementById("schedule_periods").value = "";
      document.getElementById("time_offset_minutes").value = "0";
      clearErrors();
    });

    document.querySelectorAll(".tech-toggle").forEach(cb => {
      cb.addEventListener("change", () => {
        if (currentPayload) renderTimeline();
      });
    });

    document.querySelectorAll("#report-form input, #report-form select").forEach(el => {
      el.addEventListener("input", () => {
        if (currentPayload) document.getElementById("stale-notice").style.display = "block";
      });
      el.addEventListener("change", () => {
        if (currentPayload) document.getElementById("stale-notice").style.display = "block";
      });
    });

    document.getElementById("btn-evaluate-job").addEventListener("click", () => {
      evaluateJobChange = true;
      document.getElementById("report-form").requestSubmit();
    });

    document.getElementById("btn-evaluate-retirement").addEventListener("click", () => {
      evaluateRetirement = true;
      document.getElementById("report-form").requestSubmit();
    });

    document.getElementById("btn-evaluate-income-event").addEventListener("click", () => {
      evaluateIncomeEvent = true;
      document.getElementById("report-form").requestSubmit();
    });

    document.getElementById("report-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      clearErrors();
      hideStaleResults();
      const btn = document.getElementById("btn-submit");
      const status = document.getElementById("status-msg");
      btn.disabled = true;
      status.textContent = "계산 중...";

      const body = {
        birth_date: document.getElementById("birth_date").value,
        birth_time: document.getElementById("birth_time").value,
        lat: document.getElementById("lat").value,
        lon: document.getElementById("lon").value,
        birth_tz: document.getElementById("birth_tz").value,
        start_date: document.getElementById("start_date").value,
        end_date: document.getElementById("end_date").value,
        query_tz: document.getElementById("query_tz").value,
        natal_orb: document.getElementById("natal_orb").value,
        timing_orb: document.getElementById("timing_orb").value,
        fold: document.getElementById("fold").value,
        schedule_periods: document.getElementById("schedule_periods").value,
        time_offset_minutes: document.getElementById("time_offset_minutes").value
      };
      if (evaluateJobChange) {
        body.job_change = {
          event_type: document.getElementById("job-event-type").value,
          company_relation: document.getElementById("job-relation").value,
          previous_company: document.getElementById("job-prev").value,
          new_company: document.getElementById("job-next").value,
          actual_start_date: document.getElementById("job-actual").value,
          effective_start_date: document.getElementById("job-effective").value,
          date_precision: document.getElementById("job-precision").value,
          timezone: document.getElementById("job-timezone").value,
          source_url: document.getElementById("job-source").value
        };
      }
      if (evaluateRetirement) {
        body.retirement = {
          event_type: document.getElementById("retirement-event-type").value,
          previous_company: document.getElementById("retirement-company").value,
          previous_role: document.getElementById("retirement-role").value,
          actual_retirement_date: document.getElementById("retirement-actual").value,
          effective_retirement_date: document.getElementById("retirement-effective").value,
          date_precision: document.getElementById("retirement-precision").value,
          timezone: document.getElementById("retirement-timezone").value,
          source_url: document.getElementById("retirement-source").value
        };
      }
      if (evaluateIncomeEvent) {
        body.income_event = {
          event_type: document.getElementById("income-event-type").value,
          employer: document.getElementById("income-employer").value,
          role: document.getElementById("income-role").value,
          notice_date: document.getElementById("income-notice").value,
          decision_date: document.getElementById("income-decision").value,
          salary_effective_date: document.getElementById("income-raise-effective").value,
          bonus_payment_date: document.getElementById("income-bonus-paid").value,
          date_precision: document.getElementById("income-precision").value,
          timezone: document.getElementById("income-timezone").value,
          source_url: document.getElementById("income-source").value
        };
      }

      try {
        const res = await fetch("/api/report", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body)
        });
        const data = await res.json();
        if (!res.ok) {
          evaluateJobChange = false;
          evaluateRetirement = false;
          evaluateIncomeEvent = false;
          hideStaleResults();
          showFieldErrors(data.field_errors, data.error);
          if (data.limitation) {
            showLimitationNotice(data.limitation);
          }
          status.textContent = "";
          return;
        }
        currentPayload = data;
        const jobResult = document.getElementById("job-change-result");
        if (evaluateJobChange && data.job_change) {
          const jc = data.job_change;
          const cmp = jc.astrology_comparison;
          const techniqueLabels = {
            true_solar_arc: "True Solar Arc",
            naibod_solar_arc: "Naibod Solar Arc",
            secondary_progressed_moon: "이차 진행 달"
          };
          const techniqueRows = Object.entries(cmp.candidate_days_by_technique || {}).map(([key, result]) => {
            const signedDays = result.nearest_exact_signed_days;
            const distance = signedDays === null
              ? "조회 기간 내 정확각 없음"
              : `${signedDays > 0 ? "+" : ""}${signedDays}일 (${escapeHtml(result.nearest_exact_date)})`;
            return `<tr><th scope="row">${escapeHtml(techniqueLabels[key] || key)}</th>` +
              `<td>${result.included ? "포함" : "미포함"}</td>` +
              `<td>${distance}</td><td>${result.candidate_days}/${result.query_days}일</td></tr>`;
          }).join("");
          jobResult.innerHTML =
            `<strong>${escapeHtml(jc.judgment)}</strong><br>` +
            `<span>${escapeHtml(jc.judgment_reason)}</span>` +
            (jc.basis_date
              ? `<br><strong>대조 기준일</strong> ${escapeHtml(jc.basis_date)} · ${escapeHtml(cmp.status)}` +
                `<br><strong>조회 기간 전체 후보일</strong> ${cmp.candidate_days}일 (기법 간 중복 제거)` +
                `<div class="table-wrap"><table><thead><tr><th>기법</th><th>사건일 포함</th><th>최근접 정확각</th><th>3년 후보일</th></tr></thead>` +
                `<tbody>${techniqueRows}</tbody></table></div>`
              : "") +
            (cmp.exact_matches.length ? `<br>정확일 일치 기법: ${escapeHtml(cmp.exact_matches.join(", "))}` : "") +
            (cmp.orb_period_matches.length
              ? `<br>오브 기간 일치 기법: ${escapeHtml([...new Set(cmp.orb_period_matches.map(m => m.technique))].map(key => techniqueLabels[key] || key).join(", "))}`
              : "");
          jobResult.classList.remove("hidden");
        } else {
          jobResult.classList.add("hidden");
        }
        const retirementResult = document.getElementById("retirement-result");
        if (evaluateRetirement && data.retirement) {
          const rc = data.retirement;
          const cmp = rc.astrology_comparison;
          const techniqueLabels = {
            true_solar_arc: "True Solar Arc",
            naibod_solar_arc: "Naibod Solar Arc",
            secondary_progressed_moon: "이차 진행 달"
          };
          const rows = Object.entries(cmp.candidate_days_by_technique || {}).map(([key, result]) => {
            const signedDays = result.nearest_exact_signed_days;
            const distance = signedDays === null
              ? "조회 기간 내 정확각 없음"
              : `${signedDays > 0 ? "+" : ""}${signedDays}일 (${escapeHtml(result.nearest_exact_date)})`;
            return `<tr><th scope="row">${escapeHtml(techniqueLabels[key] || key)}</th>` +
              `<td>${result.included ? "포함" : "미포함"}</td>` +
              `<td>${distance}</td><td>${result.candidate_days}/${result.query_days}일</td></tr>`;
          }).join("");
          retirementResult.innerHTML =
            `<strong>${escapeHtml(rc.judgment)}</strong><br>` +
            `<span>${escapeHtml(rc.judgment_reason)}</span>` +
            (rc.basis_date
              ? `<br><strong>대조 기준일</strong> ${escapeHtml(rc.basis_date)} · ${escapeHtml(cmp.status)}`
                + `<br><strong>조회 기간 전체 후보일</strong> ${cmp.candidate_days}일 (기법 간 중복 제거)`
                + `<div class="table-wrap"><table><thead><tr><th>기법</th><th>사건일 포함</th><th>최근접 정확각</th><th>조회 기간 후보일</th></tr></thead><tbody>${rows}</tbody></table></div>`
              : "");
          retirementResult.classList.remove("hidden");
        } else {
          retirementResult.classList.add("hidden");
        }
        const incomeResult = document.getElementById("income-event-result");
        if (evaluateIncomeEvent && data.income_event) {
          const income = data.income_event;
          const cmp = income.astrology_comparison;
          const techniqueLabels = {
            true_solar_arc: "True Solar Arc",
            naibod_solar_arc: "Naibod Solar Arc",
            secondary_progressed_moon: "이차 진행 달"
          };
          const rows = Object.entries(cmp.candidate_days_by_technique || {}).map(([key, result]) => {
            const signedDays = result.nearest_exact_signed_days;
            const distance = signedDays === null
              ? "미산출 (조회 기간 내 정확각 없음)"
              : `${signedDays > 0 ? "+" : ""}${signedDays}일 (${escapeHtml(result.nearest_exact_date)})`;
            return `<tr><th scope="row">${escapeHtml(techniqueLabels[key] || key)}</th>` +
              `<td>${result.included ? "포함" : "미포함"}</td>` +
              `<td>${distance}</td><td>${result.candidate_days}/${result.query_days}일</td></tr>`;
          }).join("");
          const eventsByTechnique = income.calculation_basis.candidate_events_by_technique;
          const evidenceTables = Object.entries(eventsByTechnique).map(([key, events]) => {
            const eventRows = events.length
              ? events.map(event =>
                `<tr><td>${escapeHtml(event.progressed_body)} → ${escapeHtml(event.natal_body)}</td>` +
                `<td>${escapeHtml(event.aspect_label)}</td>` +
                `<td>${escapeHtml(event.candidate_period)}</td>` +
                `<td>${escapeHtml(event.exact_display)}</td>` +
                `<td>${escapeHtml(event.selection_reasons.join(", ") || "미확인")}</td></tr>`
              ).join("")
              : `<tr><td colspan="5">조회 범위에 표시할 후보 기간이 없습니다.</td></tr>`;
            return `<details><summary>${escapeHtml(techniqueLabels[key] || key)} 후보 기간·정확각 (${events.length}건)</summary>` +
              `<div class="table-wrap"><table><thead><tr><th>진행 천체 → 출생점</th><th>각</th><th>후보 기간</th><th>정확각</th><th>엔진 선택 근거</th></tr></thead>` +
              `<tbody>${eventRows}</tbody></table></div></details>`;
          }).join("");
          const baseDateLabel = income.event_type === "연봉 인상"
            ? "연봉 인상 효력일"
            : income.event_type === "성과급 지급"
              ? "성과급 실제 지급일"
              : "기준일 (대조 불가)";
          const baseDateValue = income.event_type === "연봉 인상"
            ? income.salary_effective_date
            : income.event_type === "성과급 지급"
              ? income.bonus_payment_date
              : "해당 없음";
          incomeResult.innerHTML =
            `<div class="verification-box income-verification-status"><strong>실제 사례 검증 중</strong> — 연봉 인상 적격 사례 1건 · 성과급 실제 지급 적격 사례 0건.</div>` +
            `<strong>${escapeHtml(income.judgment)}</strong><br>` +
            `<span>${escapeHtml(income.judgment_reason)}</span>` +
            `<br><strong>통보일</strong> ${escapeHtml(income.notice_date)} · ` +
            `<strong>결정일</strong> ${escapeHtml(income.decision_date)}` +
            `<br><strong>${baseDateLabel}</strong> ${escapeHtml(baseDateValue)}` +
            (income.basis_date
              ? `<br><strong>대조 기준일 (${baseDateLabel})</strong> ${escapeHtml(income.basis_date)} · ${escapeHtml(cmp.status)}` +
                `<br><strong>조회 기간 전체 후보일</strong> ${cmp.candidate_days}일 (기법 간 중복 제거)` +
                `<div class="table-wrap"><table><thead><tr><th>기법</th><th>기준일 포함</th><th>최근접 정확각</th><th>조회 기간 후보일</th></tr></thead><tbody>${rows}</tbody></table></div>`
              : "") +
            `<details class="income-calculation-basis"><summary>기법별 계산 근거 보기</summary>` +
            `<p class="muted">${escapeHtml(income.calculation_basis.interpretation_note)}</p>` +
            `<strong>${escapeHtml(income.calculation_basis.interpretation_status)}</strong>` +
            evidenceTables + `</details>`;
          incomeResult.classList.remove("hidden");
        } else {
          incomeResult.classList.add("hidden");
        }
        evaluateJobChange = false;
        evaluateRetirement = false;
        evaluateIncomeEvent = false;
        activeYear = data.calendar.years[0];
        activeMonthKey = (data.calendar.months_index && data.calendar.months_index[0]) || null;
        selectedEventId = null;
        expandedMobileEventIds = new Set();
        mobileHorizExpanded = false;
        document.getElementById("desktop-timeline-view").classList.remove("mobile-expanded");
        document.getElementById("btn-toggle-horiz-timeline").textContent = "가로 타임라인 보기 (보조 보기)";
        document.getElementById("stale-notice").style.display = "none";

        document.getElementById("chart-container").innerHTML = data.chart_svg;
        document.getElementById("results-root").classList.remove("hidden");
        document.getElementById("btn-download-json").classList.remove("hidden");
        const cnt = data.report_json.career_timing.counts;
        document.getElementById("event-detail").textContent = cnt.total === 0
          ? "선택한 조회 기간에 표시할 후보 구간이 없습니다."
          : "타임라인의 후보 기간 띠 또는 정확각 마커를 클릭하면 날짜와 계산 근거를 확인할 수 있습니다.";

        renderQuerySummaryBar();
        renderYearNav();
        renderTimeline();
        renderSensitivityPanel();
        renderReadingTableHtml();
        renderEvidencePanels();
        setMobileFormCollapsed(true);

        const sensSuffix = data.time_sensitivity ? ` · 오차 비교 ±${data.time_sensitivity.offset_minutes}분` : "";
        status.textContent = cnt.total === 0
          ? `완료: 선택한 조회 기간에 표시할 후보 구간이 없습니다 (총 0건)${sensSuffix}`
          : `완료: 총 ${cnt.total}건 (True ${cnt.true_solar_arc} · Naibod ${cnt.naibod_solar_arc} · SP Moon ${cnt.secondary_progressed_moon})${sensSuffix}`;
      } catch (err) {
        hideStaleResults();
        showFieldErrors({ form: "서버 통신 중 오류가 발생했습니다: " + err.message });
        status.textContent = "";
      } finally {
        btn.disabled = false;
      }
    });
  </script>
</body>
</html>
"""
