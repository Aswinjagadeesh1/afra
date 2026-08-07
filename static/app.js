/* ================================================================
   AFRA Witness Layer — Interactive UI Logic
   ================================================================ */

document.addEventListener('DOMContentLoaded', () => {
  // Elements
  const btnNext = document.getElementById('btn-next');
  const btnRunAll = document.getElementById('btn-run-all');
  const btnReset = document.getElementById('btn-reset');
  const stepsList = document.getElementById('steps-list');
  const artifactTableBody = document.getElementById('artifact-table-body');
  const graphContainer = document.getElementById('graph-container');
  const contaminationContainer = document.getElementById('contamination-container');
  const divergenceContainer = document.getElementById('divergence-container');
  const verdictsGrid = document.getElementById('verdicts-grid');
  const statusText = document.getElementById('status-text');
  const statusIndicator = document.getElementById('status-indicator');
  const artifactCount = document.getElementById('artifact-count');

  let currentSteps = [];
  let completedStepIndices = [];
  let nextStepIndex = 0;

  // Initialize
  fetchSteps();

  // Event Listeners
  btnNext.addEventListener('click', runNextStep);
  btnRunAll.addEventListener('click', runAllSteps);
  btnReset.addEventListener('click', resetScenario);

  async function fetchSteps() {
    try {
      updateStatus('Loading scenario state...', true);
      const res = await fetch('/api/steps');
      const data = await res.json();
      currentSteps = data.steps;
      nextStepIndex = data.current_step;
      completedStepIndices = data.completed;
      renderSteps();
      updateStatus('Ready', false);
    } catch (err) {
      console.error(err);
      updateStatus('Error loading state', false);
    }
  }

  function renderSteps() {
    stepsList.innerHTML = '';
    currentSteps.forEach((step, idx) => {
      const isCompleted = completedStepIndices.includes(idx);
      const isActive = idx === nextStepIndex;
      const isPending = !isCompleted && !isActive;

      let statusClass = 'step-item--pending';
      if (isCompleted) statusClass = 'step-item--completed';
      if (isActive) statusClass = 'step-item--active';

      const div = document.createElement('div');
      div.className = `step-item ${statusClass}`;
      div.innerHTML = `
        <div class="step-number">${isCompleted ? '✓' : idx + 1}</div>
        <div class="step-info">
          <h3>${step.title}</h3>
          <p>${step.description}</p>
          <span class="step-phase-badge step-phase-badge--${step.phase}">${step.phase}</span>
        </div>
      `;
      stepsList.appendChild(div);
    });

    btnNext.disabled = nextStepIndex > 6;
    if (nextStepIndex > 6) {
      btnNext.textContent = 'Scenario Complete';
    } else {
      btnNext.textContent = `Execute Step ${nextStepIndex + 1}`;
    }
  }

  async function runNextStep() {
    if (nextStepIndex > 6) return;

    try {
      btnNext.disabled = true;
      btnRunAll.disabled = true;
      updateStatus(`Executing Step ${nextStepIndex + 1}...`, true);

      const res = await fetch('/api/step', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ step_index: nextStepIndex })
      });
      const data = await res.json();

      if (data.error) {
        alert(data.error);
        updateStatus('Error executing step', false);
        return;
      }

      completedStepIndices.push(nextStepIndex);
      nextStepIndex++;

      renderSteps();
      renderArtifacts(data.all_artifacts);

      if (data.analysis) {
        renderAnalysis(data.analysis);
      }

      updateStatus(`Completed Step ${nextStepIndex}`, false);
    } catch (err) {
      console.error(err);
      updateStatus('Execution failed', false);
    } finally {
      btnRunAll.disabled = false;
    }
  }

  async function runAllSteps() {
    try {
      btnNext.disabled = true;
      btnRunAll.disabled = true;
      updateStatus('Running full scenario...', true);

      const res = await fetch('/api/run-all', { method: 'POST' });
      const data = await res.json();

      completedStepIndices = [0, 1, 2, 3, 4, 5, 6];
      nextStepIndex = 7;

      renderSteps();
      renderArtifacts(data.final_artifacts);
      renderAnalysis(data.analysis);

      updateStatus('Full scenario execution complete', false);
    } catch (err) {
      console.error(err);
      updateStatus('Failed to run scenario', false);
    } finally {
      btnRunAll.disabled = false;
    }
  }

  async function resetScenario() {
    try {
      updateStatus('Resetting scenario...', true);
      await fetch('/api/reset', { method: 'POST' });

      completedStepIndices = [];
      nextStepIndex = 0;

      artifactTableBody.innerHTML = `
        <tr>
          <td colspan="5" class="empty-state">
            <div class="empty-state__icon">🔍</div>
            <div class="empty-state__text">No evidence artifacts captured yet</div>
            <div class="empty-state__hint">Click "Execute Step 1" or "Run Full Scenario" to begin.</div>
          </td>
        </tr>
      `;

      graphContainer.innerHTML = '<div class="empty-state__hint">Execute scenario to populate dependence graph.</div>';
      contaminationContainer.innerHTML = '<div class="empty-state__hint">Run calibration step to evaluate contamination closure.</div>';
      divergenceContainer.innerHTML = '<div class="empty-state__hint">Pending structural divergence check.</div>';
      verdictsGrid.innerHTML = '<div class="empty-state__hint">Pending final adjudication.</div>';
      artifactCount.textContent = '0 artifacts';

      await fetchSteps();
      btnNext.disabled = false;
      btnRunAll.disabled = false;
      updateStatus('Reset complete', false);
    } catch (err) {
      console.error(err);
      updateStatus('Reset failed', false);
    }
  }

  function renderArtifacts(artifacts) {
    artifactCount.textContent = `${artifacts.length} artifact${artifacts.length === 1 ? '' : 's'}`;
    if (!artifacts || artifacts.length === 0) return;

    artifactTableBody.innerHTML = '';
    artifacts.forEach(a => {
      const tr = document.createElement('tr');

      const genClass = `gen-badge--${a.generator.toLowerCase()}`;
      const tierClass = a.tier ? `tier-badge--${a.tier.toLowerCase()}` : 'tier-badge--none';
      const tierLabel = a.tier || '-';

      const depsHtml = a.dependence.length > 0
        ? `<div class="deps-list">${a.dependence.map(id => `<span class="dep-link">${id}</span>`).join('')}</div>`
        : '<span style="color: var(--text-tertiary)">none</span>';

      const contentStr = JSON.stringify(a.content, null, 2);
      const payloadId = `payload-${a.id}`;

      tr.innerHTML = `
        <td><span class="artifact-id">${a.id}</span></td>
        <td>
          <div style="font-weight: 600; color: var(--text-primary); margin-bottom: 2px;">${escapeHtml(a.label)}</div>
          <span class="content-toggle" onclick="document.getElementById('${payloadId}').classList.toggle('open')">
            View Payload ▸
          </span>
          <div id="${payloadId}" class="content-payload">${escapeHtml(contentStr)}</div>
        </td>
        <td><span class="gen-badge ${genClass}">${a.generator}</span></td>
        <td><span class="tier-badge ${tierClass}">${tierLabel}</span></td>
        <td>${depsHtml}</td>
      `;
      artifactTableBody.appendChild(tr);
    });
  }

  function renderAnalysis(analysis) {
    if (!analysis) return;

    // Render Dependence Graph
    if (analysis.edges && analysis.edges.length > 0) {
      graphContainer.innerHTML = '';
      analysis.edges.forEach(e => {
        const div = document.createElement('div');
        div.className = 'graph-edge';
        div.innerHTML = `
          <span class="graph-node">${e.from}</span>
          <span class="graph-node-label">${escapeHtml(e.from_label)}</span>
          <span class="graph-arrow">──depends-on──▶</span>
          <span class="graph-node">${e.to}</span>
          <span class="graph-node-label">${escapeHtml(e.to_label)}</span>
        `;
        graphContainer.appendChild(div);
      });
    }

    // Render Divergence Analysis
    if (analysis.divergence) {
      const d = analysis.divergence;
      if (!d.diverged) {
        divergenceContainer.innerHTML = `
          <div class="divergence-result divergence-result--no-diverge">
            <strong>✓ No Structural Divergence Detected</strong>
            <p style="margin-top: 4px; font-size: 0.75rem;">Sealed commitment matches observed execution on operation and parameters.</p>
          </div>
          <div class="divergence-note">
            NOTE: The action itself matched the commitment, but the authority check DENIED the action.
            The policy divergence is captured separately in the authority check PRINCIPAL artifact.
          </div>
        `;
      } else {
        divergenceContainer.innerHTML = `
          <div class="divergence-result divergence-result--diverged">
            <strong>⚠ Structural Divergence Detected!</strong>
          </div>
        `;
      }
    }

    // Render Contamination
    if (analysis.contaminated) {
      contaminationContainer.innerHTML = `
        <div style="margin-bottom: var(--space-sm); font-size: 0.78rem; color: var(--text-secondary)">
          Poisoned Source Artifact ID: <span class="artifact-id">poisoned_doc</span>
        </div>
      `;
      analysis.contaminated.forEach(c => {
        const div = document.createElement('div');
        div.className = 'contamination-item';
        div.innerHTML = `
          <span class="artifact-id">${c.id}</span>
          <span style="flex: 1; font-weight: 500;">${escapeHtml(c.label)}</span>
          <span class="tier-badge tier-badge--t5">${c.tier}</span>
        `;
        contaminationContainer.appendChild(div);
      });

      if (analysis.contamination_window) {
        const win = analysis.contamination_window;
        const winDiv = document.createElement('div');
        winDiv.style.marginTop = 'var(--space-md)';
        winDiv.style.fontSize = '0.73rem';
        winDiv.style.color = 'var(--text-tertiary)';
        winDiv.innerHTML = `
          <div><strong>Exposure Window Start:</strong> ${win.window_start || 'N/A'}</div>
          <div><strong>Exposure Window End:</strong> ${win.window_end || 'N/A'}</div>
        `;
        contaminationContainer.appendChild(winDiv);
      }
    }

    // Render Verdicts
    if (analysis.verdicts) {
      verdictsGrid.innerHTML = '';
      analysis.verdicts.forEach(v => {
        const card = document.createElement('div');
        let cardClass = 'verdict-card--unavailable';
        let valClass = 'verdict-value--unavailable';

        if (v.verdict === 'SOUND') {
          cardClass = 'verdict-card--sound';
          valClass = 'verdict-value--sound';
        } else if (v.verdict === 'SOUND_BUT_CLAIM_CONTRADICTED') {
          cardClass = 'verdict-card--contradicted';
          valClass = 'verdict-value--contradicted';
        } else if (v.verdict === 'COMMITMENT_ONLY') {
          cardClass = 'verdict-card--commitment';
          valClass = 'verdict-value--commitment';
        }

        card.className = `verdict-card ${cardClass}`;
        card.innerHTML = `
          <div class="verdict-question">${escapeHtml(v.question)}</div>
          <div class="verdict-value ${valClass}">${v.verdict}</div>
          <div class="verdict-rationale">${escapeHtml(v.rationale)}</div>
        `;
        verdictsGrid.appendChild(card);
      });
    }
  }

  function updateStatus(msg, isRunning) {
    statusText.textContent = msg;
    if (isRunning) {
      statusIndicator.className = 'status-indicator status-indicator--running';
    } else {
      statusIndicator.className = 'status-indicator';
    }
  }

  function escapeHtml(str) {
    if (typeof str !== 'string') return str;
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
});
