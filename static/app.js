// Writes need the owner's session; sign in from the main dashboard first.
const browserFetch = window.fetch.bind(window);
window.fetch = async (url, options = {}) => {
  if ((options.method || 'GET') === 'GET') return browserFetch(url, options);
  const session = await (await browserFetch('/api/auth/session')).json();
  // This page shows investigations from saved history, which visitor runs are not in. Do not spend their quota.
  if (!session.authenticated && url.endsWith('/discussions')) {
    return new Response(JSON.stringify({ detail: 'Run investigations from the main dashboard.' }), { status: 403 });
  }
  return browserFetch(url, { ...options, headers: { ...options.headers, 'X-CSRF-Token': session.csrf_token || '' } });
};

const form = document.querySelector('#lookup-form');
const input = document.querySelector('#package');
const statusLine = document.querySelector('#status');
const report = document.querySelector('#report');
const trackForm = document.querySelector('#track-form');
const trackInput = document.querySelector('#track-package');
const manifestForm = document.querySelector('#manifest-form');
const manifestInput = document.querySelector('#manifest-file');
const manifestProjectName = document.querySelector('#manifest-project-name');
const manifestStatus = document.querySelector('#manifest-status');
const projectList = document.querySelector('#project-list');
const trackedList = document.querySelector('#tracked-list');
const datasetStatus = document.querySelector('#dataset-status');

function node(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}

function render(data) {
  report.replaceChildren();
  const head = node('div', 'report-head');
  const title = node('div');
  title.append(node('h2', '', data.name), node('p', '', `${data.summary} · version ${data.version || 'unknown'}`));
  const score = node('div', `score${data.score >= 60 ? ' warn' : ''}`);
  score.append(node('strong', '', `${data.score}/100`), node('span', '', data.level));
  head.append(title, score);
  report.append(head, node('p', 'note', data.score_note));
  const signals = node('div', 'signals');
  for (const item of data.signals) {
    const card = node('article', 'signal');
    card.append(node('small', '', item.label), node('strong', '', String(item.value)));
    const effect = node('div', `effect${item.effect === 'raises' ? ' raises' : ''}`, item.effect === 'raises' ? 'Risk signal' : item.effect === 'lowers' ? 'Recent activity' : 'Context');
    card.append(effect, node('p', '', item.detail));
    signals.append(card);
  }
  report.append(signals);
  const links = node('nav', 'links');
  for (const item of data.evidence) {
    const a = node('a', '', item.label);
    a.href = item.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
    links.append(a);
  }
  report.append(links);
  const discussionBox = node('section', 'llm-box');
  discussionBox.append(node('h3', '', 'AI maintenance investigator'), node('p', 'history-hint', 'The agent can inspect repository status, search issues, and read relevant threads. Every finding must link to an exact source quote.'));
  const analyzeButton = node('button', 'analyze-button', 'Investigate maintenance signals');
  analyzeButton.type = 'button';
  const analysisResults = node('div', 'llm-results');
  analyzeButton.addEventListener('click', async () => {
    analyzeButton.disabled = true;
    analysisResults.replaceChildren(node('p', 'history-empty', 'Agent is inspecting repository data and searching relevant discussions…'));
    try {
      const response = await fetch(`/api/package/${encodeURIComponent(data.name)}/discussions`, { method: 'POST' });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Discussion review failed.');
      await loadDiscussionHistory(data.name, analysisResults);
    } catch (error) {
      analysisResults.replaceChildren(node('p', 'history-empty', error.message));
    } finally {
      analyzeButton.disabled = false;
    }
  });
  discussionBox.append(analyzeButton, analysisResults);
  report.append(discussionBox);
  loadDiscussionHistory(data.name, analysisResults);
  const history = node('section', 'history');
  history.append(node('h3', '', 'Risk score history'), node('p', 'history-hint', 'Each check is saved on this device. Check again later to build a trend.'));
  const chart = node('div', 'chart-loading', 'Loading saved checks…');
  history.append(chart);
  report.append(history, node('p', 'meta', `Checked ${new Date(data.checked_at).toLocaleString()}`));
  report.hidden = false;
  loadHistory(data.name, chart);
}

async function loadDiscussionHistory(packageName, container) {
  try {
    const response = await fetch(`/api/discussion-history/${encodeURIComponent(packageName)}`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not load saved discussion reviews.');
    container.replaceChildren();
    if (!result.analyses.length) {
      container.append(node('p', 'history-empty', 'No saved discussion reviews yet.'));
      return;
    }
    const renderAnalysis = (analysis) => {
      const run = node('article', 'llm-run');
      run.append(node('p', 'llm-run-meta', `${new Date(analysis.checked_at).toLocaleString()} · reviewed ${analysis.discussions_reviewed} issue discussions`));
      if (analysis.recommendation) {
        const labels = { keep_watching: 'Keep watching', review_alternatives: 'Review alternatives', no_clear_concern: 'No clear concern found' };
        run.append(node('strong', 'llm-agent-decision', labels[analysis.recommendation] || analysis.recommendation));
      }
      if (analysis.assessment) run.append(node('p', 'history-hint', analysis.assessment));
      if (analysis.tool_trace?.length) {
        const names = analysis.tool_trace.map((item) => item.tool.replaceAll('_', ' '));
        run.append(node('p', 'llm-run-meta', `Agent tools: ${names.join(' · ')}${analysis.model ? ` · ${analysis.provider}/${analysis.model}` : ''}${analysis.latency_ms ? ` · ${(analysis.latency_ms / 1000).toFixed(1)}s` : ''}`));
      }
      if (!analysis.findings.length) {
        run.append(node('p', 'history-empty', 'No explicit maintenance concern found in the reviewed discussions.'));
      }
      for (const finding of analysis.findings) {
        const card = node('div', 'llm-finding');
        card.append(node('strong', '', finding.summary), node('blockquote', '', `“${finding.quote}”`));
        const sources = finding.sources?.length ? finding.sources : [{ url: finding.source_url, title: finding.source_title }];
        for (const [index, item] of sources.entries()) {
          if (!item.url) continue;
          const label = sources.length > 1 ? `View source issue ${index + 1} of ${sources.length}` : 'View source issue';
          const source = node('a', '', `${label} · ${finding.confidence} confidence`);
          source.href = item.url; source.target = '_blank'; source.rel = 'noopener noreferrer';
          card.append(source);
          if (index < sources.length - 1) card.append(document.createTextNode(' · '));
        }
        run.append(card);
      }
      return run;
    };
    const [latest, ...earlier] = result.analyses;
    container.append(renderAnalysis(latest));
    if (earlier.length) {
      const history = node('details', 'llm-previous-reviews');
      history.append(node('summary', '', `Show previous reviews (${earlier.length})`));
      for (const analysis of earlier) history.append(renderAnalysis(analysis));
      container.append(history);
    }
    container.append(node('p', 'history-hint', 'Saved LLM findings are clues for human review. Quotes are checked against fetched public discussion text.'));
  } catch (error) {
    container.replaceChildren(node('p', 'history-empty', error.message));
  }
}

async function loadHistory(packageName, container) {
  try {
    const response = await fetch(`/api/history/${encodeURIComponent(packageName)}`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not load history.');
    const rows = result.snapshots;
    container.replaceChildren();
    if (rows.length < 2) {
      container.append(node('p', 'history-empty', 'This is the first saved check. Run another check later to compare scores.'));
      return;
    }
    const width = 620, height = 170, left = 32, right = 14, top = 15, bottom = 35;
    const plotW = width - left - right, plotH = height - top - bottom;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', `0 0 ${width} ${height}`); svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', 'Saved risk scores over time');
    const y = (score) => top + plotH - (Number(score) / 100) * plotH;
    [0, 50, 100].forEach((score) => {
      const line = document.createElementNS(svg.namespaceURI, 'line');
      line.setAttribute('x1', left); line.setAttribute('x2', width - right); line.setAttribute('y1', y(score)); line.setAttribute('y2', y(score)); line.setAttribute('class', 'gridline'); svg.append(line);
      const label = document.createElementNS(svg.namespaceURI, 'text');
      label.setAttribute('x', 0); label.setAttribute('y', y(score) + 4); label.setAttribute('class', 'axis-label'); label.textContent = String(score); svg.append(label);
    });
    const points = rows.map((row, i) => ({ x: left + i * plotW / (rows.length - 1), y: y(row.score), row }));
    const path = document.createElementNS(svg.namespaceURI, 'polyline');
    path.setAttribute('points', points.map((point) => `${point.x},${point.y}`).join(' ')); path.setAttribute('class', 'score-line'); svg.append(path);
    points.forEach((point) => {
      const circle = document.createElementNS(svg.namespaceURI, 'circle');
      circle.setAttribute('cx', point.x); circle.setAttribute('cy', point.y); circle.setAttribute('r', '4'); circle.setAttribute('class', 'score-dot');
      const title = document.createElementNS(svg.namespaceURI, 'title');
      title.textContent = `${point.row.score}/100 · ${new Date(point.row.checked_at).toLocaleString()}`;
      circle.append(title); svg.append(circle);
    });
    const labels = node('div', 'chart-labels');
    labels.append(node('span', '', new Date(rows[0].checked_at).toLocaleDateString()), node('span', '', new Date(rows[rows.length - 1].checked_at).toLocaleDateString()));
    container.append(svg, labels);
  } catch (error) {
    container.replaceChildren(node('p', 'history-empty', error.message));
  }
}

async function loadTracked() {
  try {
    const response = await fetch('/api/tracked');
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not load watchlist.');
    trackedList.replaceChildren();
    for (const item of result.packages) {
      const row = node('div', 'tracked-row');
      const details = node('div', 'tracked-details');
      details.append(node('strong', '', item.package_name), node('span', '', item.checked_at ? `Last checked ${new Date(item.checked_at).toLocaleString()} · score ${item.score}/100` : 'Waiting for first check'));
      if (item.alert) details.append(node('span', 'tracked-alert', item.alert));
      const actions = node('div', 'tracked-actions');
      const check = node('button', 'small-button', 'Check now');
      check.type = 'button';
      check.addEventListener('click', () => { input.value = item.package_name; form.requestSubmit(); });
      const analyze = node('button', 'small-button', 'AI discussion review');
      analyze.type = 'button';
      analyze.title = 'Send recent public GitHub discussions to the configured AI provider for a one-time review.';
      const discussionResults = node('div', 'tracked-discussion-results');
      analyze.addEventListener('click', async () => {
        analyze.disabled = true;
        discussionResults.replaceChildren(node('p', 'history-empty', 'Reviewing recent public discussions…'));
        try {
          const response = await fetch(`/api/package/${encodeURIComponent(item.package_name)}/discussions`, { method: 'POST' });
          const result = await response.json();
          if (!response.ok) throw new Error(result.detail || 'Discussion review failed.');
          await loadDiscussionHistory(item.package_name, discussionResults);
        } catch (error) {
          discussionResults.replaceChildren(node('p', 'history-empty', error.message));
        } finally {
          analyze.disabled = false;
        }
      });
      const remove = node('button', 'remove-button', 'Remove');
      remove.type = 'button';
      remove.addEventListener('click', async () => {
        await fetch(`/api/tracked/${encodeURIComponent(item.package_name)}`, { method: 'DELETE' });
        loadTracked();
      });
      details.append(discussionResults);
      actions.append(check, analyze, remove); row.append(details, actions);
      trackedList.append(row);
    }
    loadProjects();
  } catch (error) {
    trackedList.replaceChildren(node('p', 'watch-help', error.message));
  }
}

trackForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const name = trackInput.value.trim();
  if (!name) return;
  const response = await fetch(`/api/tracked/${encodeURIComponent(name)}`, { method: 'POST' });
  const result = await response.json();
  if (!response.ok) {
    statusLine.textContent = result.detail || 'Could not add package.';
    return;
  }
  trackInput.value = '';
  statusLine.textContent = `${name} added. It will be included in the next daily check.`;
  loadTracked();
});

manifestForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = manifestInput.files?.[0];
  if (!file) return;
  manifestStatus.textContent = `Reading ${file.name}…`;
  try {
    const response = await fetch('/api/import-manifest', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        filename: file.name,
        project_name: manifestProjectName.value.trim(),
        content: await file.text(),
      }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not import that dependency file.');
    const ignored = result.ignored_entries ? ` ${result.ignored_entries} unsupported entries were skipped.` : '';
    manifestStatus.textContent = `${result.message}${ignored} New packages will be checked on the next daily run.`;
    manifestInput.value = '';
    await loadTracked();
  } catch (error) {
    manifestStatus.textContent = error.message;
  }
});

async function loadProjects() {
  try {
    const response = await fetch('/api/projects');
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not load project groups.');
    projectList.replaceChildren();
    if (!result.projects.length && !result.unassigned_packages.length) {
      projectList.append(node('p', 'watch-help', 'Import a dependency file to create your first project group.'));
      return;
    }
    for (const project of result.projects) {
      const card = node('article', 'project-card');
      const heading = node('div', 'project-card-head');
      heading.append(node('strong', '', project.name), node('span', '', `${project.dependencies.length} dependencies · ${project.source_filename}`));
      card.append(heading);
      if (project.dependencies.length) {
        const list = node('ul', 'project-dependencies');
        for (const dependency of project.dependencies) {
          const item = node('li');
          const status = dependency.checked_at
            ? `${new Date(dependency.checked_at).toLocaleString()} · ${dependency.score}/100`
            : 'Waiting for first check';
          item.append(node('strong', '', dependency.package_name), node('span', '', status));
          list.append(item);
        }
        card.append(list);
      } else {
        card.append(node('p', 'watch-help', 'No dependencies are currently tracked for this project.'));
      }
      projectList.append(card);
    }
    if (result.unassigned_packages.length) {
      const card = node('article', 'project-card');
      card.append(node('strong', '', `Unassigned packages (${result.unassigned_packages.length})`));
      card.append(node('p', 'watch-help', 'These are in the watchlist but have not been linked to an imported project.'));
      projectList.append(card);
    }
  } catch (error) {
    projectList.replaceChildren(node('p', 'watch-help', error.message));
  }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const name = input.value.trim();
  if (!name) return;
  statusLine.textContent = `Checking ${name}…`;
  report.hidden = true;
  try {
    const response = await fetch(`/api/package/${encodeURIComponent(name)}/check`, { method: 'POST' });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Lookup failed.');
    render(result);
    statusLine.textContent = 'Report ready. Review the source links before making a dependency decision.';
    loadTracked();
  } catch (error) {
    statusLine.textContent = error.message;
  }
});

loadTracked();
loadDatasetSummary();

async function loadDatasetSummary() {
  try {
    const response = await fetch('/api/dataset/summary');
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not load dataset status.');
    datasetStatus.replaceChildren(
      node('strong', '', `${result.labeled_examples} labeled examples`),
      node('span', '', `${result.snapshots} saved package snapshots`),
      node('p', '', result.inactivity_proxy),
      node('p', 'history-hint', result.note),
    );
  } catch (error) {
    datasetStatus.textContent = error.message;
  }
}
