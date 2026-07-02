(function () {
  'use strict';

  console.log('[Mapper] interactive_mapper.js loaded');

  var configEl = document.getElementById('mapper-config');
  var cfg = configEl ? JSON.parse(configEl.textContent) : {};

  console.log('[Mapper] cfg:', cfg);

  // ── Form step ──────────────────────────────────────────────────────────────
  if (cfg.step === 'form') {
    console.log('[Mapper] Initialising form step. tabsUrl:', cfg.tabsUrl);

    var urlInput   = document.getElementById('sheetUrlInput');
    var tabSelect  = document.getElementById('tabSelect');
    var statusSpan = document.getElementById('tabsStatus');
    var loadBtn    = document.getElementById('loadTabsBtn');

    console.log('[Mapper] DOM elements:', { urlInput: urlInput, tabSelect: tabSelect, statusSpan: statusSpan, loadBtn: loadBtn });

    if (!loadBtn) {
      console.error('[Mapper] #loadTabsBtn not found — event listener not attached.');
      return;
    }

    loadBtn.addEventListener('click', function () {
      console.log('[Mapper] Load Tabs clicked');

      var url = urlInput ? urlInput.value.trim() : '';
      console.log('[Mapper] Sheet URL input:', url);

      if (!url) {
        if (statusSpan) statusSpan.textContent = 'Paste a sheet URL first.';
        console.log('[Mapper] No URL provided — aborting');
        return;
      }

      if (statusSpan) statusSpan.textContent = 'Loading tabs…';
      loadBtn.disabled = true;

      var fetchUrl = cfg.tabsUrl + '?sheet_url=' + encodeURIComponent(url);
      console.log('[Mapper] Fetch URL:', fetchUrl);

      fetch(fetchUrl)
        .then(function (r) {
          console.log('[Mapper] Response status:', r.status);
          return r.json();
        })
        .then(function (data) {
          console.log('[Mapper] Response data:', data);
          loadBtn.disabled = false;
          if (data.error) {
            if (statusSpan) statusSpan.textContent = 'Error: ' + data.error;
            console.error('[Mapper] Endpoint error:', data.error);
            return;
          }
          if (tabSelect) {
            tabSelect.innerHTML = '';
            data.tabs.forEach(function (tab) {
              var opt = document.createElement('option');
              opt.value = tab; opt.textContent = tab;
              tabSelect.appendChild(opt);
            });
          }
          if (statusSpan) statusSpan.textContent = data.tabs.length + ' tab(s) found.';
        })
        .catch(function (err) {
          console.error('[Mapper] Fetch error:', err);
          loadBtn.disabled = false;
          if (statusSpan) statusSpan.textContent = 'Request failed.';
        });
    });

    console.log('[Mapper] Click listener attached to #loadTabsBtn');
  }

  // ── Preview step ───────────────────────────────────────────────────────────
  if (cfg.step === 'preview') {

  // Move modals to <body> immediately so position:fixed resolves to the
  // true viewport before any button listener can fire.
  document.querySelectorAll('.modal').forEach(function (m) {
    document.body.appendChild(m);
  });

  // ── Config from MAPPER_CONFIG ─────────────────────────────────────────────
  var EXISTING    = cfg.existing   || {};
  var SHEET_DATA  = JSON.parse(document.getElementById('sheet-data-json').textContent);
  var CSRF_TOKEN  = cfg.csrfToken  || '';
  var MAPPING_ID  = (cfg.mappingId != null) ? cfg.mappingId : null;
  var LIST_URL    = cfg.listUrl    || '/';
  var TMETA       = cfg.sheetMeta  || {};

  // ── State ─────────────────────────────────────────────────────────────────
  var fields_list    = [];   // [{key, name, type, custom}, ...]
  var field_mappings = {};   // {key: {cell|range, type}}
  var range_tracking = {};   // {key: {startCell}}
  var active_field   = null; // currently selected field key

  // ── Column letter helpers ─────────────────────────────────────────────────
  function columnLetterToIndex(letter) {
    var idx = 0;
    for (var i = 0; i < letter.length; i++) idx = idx * 26 + (letter.charCodeAt(i) - 64);
    return idx - 1;
  }

  function indexToColumnLetter(index) {
    var letter = '', n = index + 1;
    while (n > 0) { n -= 1; letter = String.fromCharCode(65 + (n % 26)) + letter; n = Math.floor(n / 26); }
    return letter;
  }

  // ── Range helpers ─────────────────────────────────────────────────────────
  function constructRange(startRef, endRef) {
    var sm = startRef.match(/([A-Z]+)(\d+)/);
    var em = endRef.match(/([A-Z]+)(\d+)/);
    if (!sm || !em) return startRef + ':' + endRef;
    var minCol = Math.min(columnLetterToIndex(sm[1]), columnLetterToIndex(em[1]));
    var maxCol = Math.max(columnLetterToIndex(sm[1]), columnLetterToIndex(em[1]));
    var minRow = Math.min(parseInt(sm[2], 10), parseInt(em[2], 10));
    var maxRow = Math.max(parseInt(sm[2], 10), parseInt(em[2], 10));
    return indexToColumnLetter(minCol) + minRow + ':' + indexToColumnLetter(maxCol) + maxRow;
  }

  function getRefsInRange(rangeStr) {
    var parts = rangeStr.split(':');
    if (parts.length !== 2) return [rangeStr];
    var sm = parts[0].match(/([A-Z]+)(\d+)/);
    var em = parts[1].match(/([A-Z]+)(\d+)/);
    if (!sm || !em) return [];
    var minCol = Math.min(columnLetterToIndex(sm[1]), columnLetterToIndex(em[1]));
    var maxCol = Math.max(columnLetterToIndex(sm[1]), columnLetterToIndex(em[1]));
    var minRow = Math.min(parseInt(sm[2], 10), parseInt(em[2], 10));
    var maxRow = Math.max(parseInt(sm[2], 10), parseInt(em[2], 10));
    var refs = [];
    for (var r = minRow; r <= maxRow; r++)
      for (var c = minCol; c <= maxCol; c++)
        refs.push(indexToColumnLetter(c) + r);
    return refs;
  }

  // ── HTML escape helper ────────────────────────────────────────────────────
  function esc(str) {
    return String(str)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  // ── Sheet table rendering ─────────────────────────────────────────────────
  function renderSheetTable(sheetData) {
    var table = document.getElementById('sheet-preview-table');
    table.innerHTML = '';

    var colgroup = document.createElement('colgroup');
    sheetData.columns.forEach(function (col) {
      var el = document.createElement('col');
      el.style.width = col.pixelWidth + 'px';
      colgroup.appendChild(el);
    });
    table.appendChild(colgroup);

    var coveredCells = new Set();
    sheetData.mergedRanges.forEach(function (m) {
      for (var r = m.startRow; r < m.endRow; r++)
        for (var c = m.startCol; c < m.endCol; c++) {
          var ref = indexToColumnLetter(c) + (r + 1);
          if (ref !== m.topLeftRef) coveredCells.add(ref);
        }
    });

    var mergeByRef = {};
    sheetData.mergedRanges.forEach(function (m) { mergeByRef[m.topLeftRef] = m; });

    sheetData.rows.forEach(function (row) {
      var tr = document.createElement('tr');
      tr.style.height = row.height + 'px';

      row.cells.forEach(function (cell) {
        if (coveredCells.has(cell.ref)) return;
        var td = document.createElement('td');
        td.dataset.ref = cell.ref;
        td.textContent = cell.value || '';
        var merge = mergeByRef[cell.ref];
        if (merge) {
          td.colSpan = merge.endCol - merge.startCol;
          td.rowSpan = merge.endRow - merge.startRow;
        }
        tr.appendChild(td);
      });

      table.appendChild(tr);
    });
  }

  // ── Highlights ────────────────────────────────────────────────────────────
  function applyHighlights() {
    document.querySelectorAll('#sheet-preview-table td').forEach(function (td) {
      td.style.background = '';
      td.style.outline    = '';
    });

    Object.entries(field_mappings).forEach(function (entry) {
      var m = entry[1];
      var refs = m.range ? getRefsInRange(m.range) : (m.cell ? [m.cell] : []);
      refs.forEach(function (ref) {
        var td = document.querySelector('#sheet-preview-table td[data-ref="' + ref + '"]');
        if (td) { td.style.background = 'rgba(26,115,232,0.18)'; td.style.outline = '2px solid #1a73e8'; }
      });
    });

    // Amber for pending range start cell
    if (active_field && range_tracking[active_field]) {
      var td = document.querySelector(
        '#sheet-preview-table td[data-ref="' + range_tracking[active_field].startCell + '"]'
      );
      if (td) { td.style.background = 'rgba(249,171,0,0.45)'; td.style.outline = '2px solid #f9ab00'; }
    }
  }

  // ── Fields list rendering ─────────────────────────────────────────────────
  function renderFieldsList() {
    var list = document.getElementById('fields-list');
    list.innerHTML = '';

    if (fields_list.length === 0) {
      list.innerHTML = '<p style="color:#9aa0a6;font-size:12px;margin:8px 4px;">No fields yet. Add a custom field above.</p>';
      return;
    }

    fields_list.forEach(function (field) {
      var mapping    = field_mappings[field.key];
      var isActive   = (field.key === active_field);
      var mappingRef = mapping ? (mapping.range || mapping.cell || '') : '';
      var typeBadge  = (field.type === 'table_column' || field.type === 'table') ? ' (range)' : '';

      var div = document.createElement('div');
      div.className = 'field-item' + (isActive ? ' active' : '') + (mapping ? ' mapped' : '');

      div.innerHTML =
        '<div class="field-name-area" data-key="' + esc(field.key) + '">' +
          (mapping ? '<span class="check-mark">✓</span>' : '') +
          '<span class="field-name">' + esc(field.name) + '</span>' +
          '<span class="field-type-badge">' + esc(typeBadge) + '</span>' +
        '</div>' +
        (mappingRef ? '<span class="field-cell-ref">' + esc(mappingRef) + '</span>' : '') +
        '<div class="field-actions">' +
          '<button class="rename-btn" data-key="' + esc(field.key) + '" title="Rename">✎</button>' +
          '<button class="delete-btn" data-key="' + esc(field.key) + '" title="Delete">×</button>' +
        '</div>';

      div.querySelector('.field-name-area').addEventListener('click', function () {
        selectField(field.key);
      });
      div.querySelector('.rename-btn').addEventListener('click', function (e) {
        e.stopPropagation();
        openRenameModal(field.key);
      });
      div.querySelector('.delete-btn').addEventListener('click', function (e) {
        e.stopPropagation();
        deleteField(field.key);
      });

      list.appendChild(div);
    });
  }

  // ── Select field ──────────────────────────────────────────────────────────
  function selectField(fieldKey) {
    // Clear pending range if switching to a different field
    if (active_field !== fieldKey && range_tracking[active_field]) {
      delete range_tracking[active_field];
    }

    active_field = fieldKey;
    var field = fields_list.find(function (f) { return f.key === fieldKey; });
    var isRange = field && (field.type === 'table_column' || field.type === 'table');
    var hint = document.getElementById('mapping-hint');
    var table = document.getElementById('sheet-preview-table');

    if (field) {
      hint.textContent = isRange
        ? '↕ ' + field.name + ': click start cell, then end cell'
        : '→ ' + field.name + ': click the cell to map';
      table.classList.add('active-field');
    }

    renderFieldsList();
    applyHighlights();
  }

  // ── Delete field ──────────────────────────────────────────────────────────
  function deleteField(fieldKey) {
    var field = fields_list.find(function (f) { return f.key === fieldKey; });
    if (!field) return;

    if (field_mappings[fieldKey] &&
        !confirm('Delete "' + field.name + '"? This will remove its mapping.')) return;

    fields_list = fields_list.filter(function (f) { return f.key !== fieldKey; });
    delete field_mappings[fieldKey];
    delete range_tracking[fieldKey];

    if (active_field === fieldKey) {
      active_field = null;
      document.getElementById('sheet-preview-table').classList.remove('active-field');
      document.getElementById('mapping-hint').textContent =
        '↖ Select a field on the left, then click a cell to map';
    }

    renderFieldsList();
    updateMappedSummary();
    applyHighlights();
  }

  // ── Rename modal ──────────────────────────────────────────────────────────
  function openRenameModal(fieldKey) {
    var field = fields_list.find(function (f) { return f.key === fieldKey; });
    if (!field) return;
    var modal = document.getElementById('rename-field-modal');
    var input = document.getElementById('rename-field-input');
    var typeSelect = document.getElementById('rename-field-type');
    input.value = field.name;
      if (typeSelect) typeSelect.value = field.type || 'text';
    modal.dataset.fieldKey = fieldKey;
    modal.style.display = 'flex';
    setTimeout(function () { input.focus(); input.select(); }, 50);
  }

  function saveRenameField() {
    var modal    = document.getElementById('rename-field-modal');
    var fieldKey = modal.dataset.fieldKey;
    var newName  = document.getElementById('rename-field-input').value.trim();
    var newType = document.getElementById('rename-field-type').value;
    if (!newName) { alert('Field name cannot be empty.'); return; }
    var field = fields_list.find(function (f) { return f.key === fieldKey; });
    if (field) {
      field.name = newName;
      field.type = newType;

      if (field_mappings[fieldKey]) {
        field_mappings[fieldKey].type = newType;

        if (newType === 'table_column' || newType === 'table') {
          delete field_mappings[fieldKey].cell;
        } else {
          delete field_mappings[fieldKey].range;
        }
      }
    }
    modal.style.display = 'none';
    renderFieldsList();
    updateMappedSummary();
    applyHighlights();
  }

  document.getElementById('rename-field-save').addEventListener('click', saveRenameField);
  document.getElementById('rename-field-cancel').addEventListener('click', function () {
    document.getElementById('rename-field-modal').style.display = 'none';
  });
  document.getElementById('rename-field-input').addEventListener('keydown', function (e) {
    if (e.key === 'Enter') saveRenameField();
    if (e.key === 'Escape') document.getElementById('rename-field-modal').style.display = 'none';
  });

  // ── Custom field modal ────────────────────────────────────────────────────
  document.getElementById('add-custom-field-btn').addEventListener('click', function () {
    document.getElementById('custom-field-name').value = '';
    document.getElementById('custom-field-type').value = 'text';
    document.getElementById('custom-field-modal').style.display = 'flex';
    setTimeout(function () { document.getElementById('custom-field-name').focus(); }, 50);
  });

  function saveCustomField() {
    var name = document.getElementById('custom-field-name').value.trim();
    var type = document.getElementById('custom-field-type').value;
    if (!name) { alert('Field name cannot be empty.'); return; }

    // Generate unique key from name
    var baseKey = name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') || 'field';
    var key = baseKey, counter = 1;
    while (fields_list.find(function (f) { return f.key === key; })) {
      key = baseKey + '_' + counter++;
    }

    fields_list.push({ key: key, name: name, type: type, custom: true });
    document.getElementById('custom-field-modal').style.display = 'none';
    renderFieldsList();
    // Auto-select the new field
    selectField(key);
  }

  document.getElementById('custom-field-save').addEventListener('click', saveCustomField);
  document.getElementById('custom-field-cancel').addEventListener('click', function () {
    document.getElementById('custom-field-modal').style.display = 'none';
  });
  document.getElementById('custom-field-name').addEventListener('keydown', function (e) {
    if (e.key === 'Enter') saveCustomField();
    if (e.key === 'Escape') document.getElementById('custom-field-modal').style.display = 'none';
  });

  // Click backdrop to close modals
  document.querySelectorAll('.modal').forEach(function (modal) {
    modal.addEventListener('click', function (e) {
      if (e.target === modal) modal.style.display = 'none';
    });
  });

  // ── Cell click handler ────────────────────────────────────────────────────
  document.getElementById('sheet-preview-table').addEventListener('click', function (e) {
    var td = e.target.closest('td');
    if (!td || !td.dataset.ref) return;

    var cellRef = td.dataset.ref;

    if (!active_field) {
      // Auto-select first unmapped field
      var next = fields_list.find(function (f) { return !field_mappings[f.key]; });
      if (next) selectField(next.key);
      return;
    }

    var field   = fields_list.find(function (f) { return f.key === active_field; });
    var isRange = field && (field.type === 'table_column' || field.type === 'table');
    var hint    = document.getElementById('mapping-hint');

    if (isRange) {
      if (!range_tracking[active_field]) {
        // First click — record start cell
        range_tracking[active_field] = { startCell: cellRef };
        applyHighlights();
        hint.textContent = (field ? field.name : active_field) +
          ' start: ' + cellRef + ' — now click the end cell';
      } else {
        // Second click — build range and save
        var range = constructRange(range_tracking[active_field].startCell, cellRef);
        delete range_tracking[active_field];
        field_mappings[active_field] = { range: range, type: field ? field.type : 'table_column' };
        hint.textContent = '✓ ' + (field ? field.name : active_field) + ' → ' + range;
        renderFieldsList();
        updateMappedSummary();
        applyHighlights();
        _advanceToNext(active_field);
      }
    } else {
      // Single cell
      field_mappings[active_field] = { cell: cellRef, type: field ? field.type : 'text' };
      hint.textContent = '✓ ' + (field ? field.name : active_field) + ' → ' + cellRef;
      renderFieldsList();
      updateMappedSummary();
      applyHighlights();
      _advanceToNext(active_field);
    }
  });

  function _advanceToNext(prevKey) {
    var next = fields_list.find(function (f) { return f.key !== prevKey && !field_mappings[f.key]; });
    if (next) {
      setTimeout(function () { selectField(next.key); }, 250);
    } else {
      active_field = null;
      document.getElementById('sheet-preview-table').classList.remove('active-field');
    }
  }

  // ── Mapped summary ────────────────────────────────────────────────────────
  function updateMappedSummary() {
    var tbody    = document.getElementById('mapped-summary-body');
    var note     = document.getElementById('confirm-note');
    var mappedKs = Object.keys(field_mappings);
    tbody.innerHTML = '';

    mappedKs.forEach(function (key) {
      var m     = field_mappings[key];
      var field = fields_list.find(function (f) { return f.key === key; });
      if (!field) return;
      var ref = m.range || m.cell || '';
      var tr  = document.createElement('tr');
      tr.innerHTML =
        '<td>' + esc(field.name) + '</td>' +
        '<td>' + esc(ref) + '</td>' +
        '<td>' + esc(m.type || '') + '</td>' +
        '<td><button class="summary-delete-btn" data-key="' + esc(key) + '" title="Remove">×</button></td>';
      tbody.appendChild(tr);
    });

    note.textContent = mappedKs.length > 0
      ? mappedKs.length + ' of ' + fields_list.length + ' field(s) mapped.'
      : '';
  }

  // Delete via summary table
  document.getElementById('mapped-summary-body').addEventListener('click', function (e) {
    if (e.target.classList.contains('summary-delete-btn')) {
      deleteField(e.target.dataset.key);
    }
  });

  // ── Confirm / save ────────────────────────────────────────────────────────
  document.getElementById('confirm-template-btn').addEventListener('click', function () {
    var mappedCount = Object.keys(field_mappings).length;
    if (mappedCount === 0) {
      alert('Please map at least one field before saving.');
      return;
    }

    var btn = document.getElementById('confirm-template-btn');
    btn.disabled    = true;
    btn.textContent = 'Saving…';

    var payload = {
      fields:        fields_list,
      mappings:      field_mappings,
      sheet_id:      TMETA.sheet_id,
      tab_name:      TMETA.tab_name,
      template_type: TMETA.template_type,
      name:          TMETA.name,
      mapping_id:    MAPPING_ID,
      project_id:    TMETA.project_id,
    };

    fetch(window.location.pathname, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken':  CSRF_TOKEN,
      },
      body: JSON.stringify(payload),
    })
    .then(function (r) {
      if (r.ok) return r.json();
      throw new Error('Server error ' + r.status);
    })
    .then(function (data) {
      if (data.success) {
        alert('Template saved successfully!');
        window.location.href = data.redirect_url || LIST_URL;
      } else {
        alert('Error: ' + (data.error || 'Unknown error'));
      }
    })
    .catch(function (err) {
      alert('Error saving template: ' + err.message);
    })
    .finally(function () {
      btn.disabled    = false;
      btn.textContent = 'Confirm Template';
    });
  });

  // ── Reset all ─────────────────────────────────────────────────────────────
  document.getElementById('reset-all-btn').addEventListener('click', function () {
    if (!confirm('Reset all mappings? This cannot be undone.')) return;
    field_mappings = {};
    range_tracking = {};
    active_field   = null;
    document.getElementById('sheet-preview-table').classList.remove('active-field');
    document.getElementById('mapping-hint').textContent =
      '↖ Select a field on the left, then click a cell to map';
    renderFieldsList();
    updateMappedSummary();
    applyHighlights();
    if (fields_list.length > 0) selectField(fields_list[0].key);
  });

  // ── Tab switcher ──────────────────────────────────────────────────────────
  window.switchTab = function (tabName) {
    var f = document.createElement('form');
    f.method = 'POST';
    f.action = window.location.href;
    var params = {
      csrfmiddlewaretoken: CSRF_TOKEN,
      step:          'fetch',
      sheet_url:     cfg.sheetUrl     || '',
      template_type: cfg.templateType || '',
      tab_name:      tabName,
      name:          cfg.name         || '',
    };
    if (cfg.projectId != null) {
      params.project_id = String(cfg.projectId);
    }
    Object.entries(params).forEach(function (entry) {
      var inp = document.createElement('input');
      inp.type = 'hidden'; inp.name = entry[0]; inp.value = entry[1];
      f.appendChild(inp);
    });
    document.body.appendChild(f);
    f.submit();
  };

  // ── Init ──────────────────────────────────────────────────────────────────
  document.addEventListener('DOMContentLoaded', function () {
    if (!SHEET_DATA || !SHEET_DATA.rows || SHEET_DATA.rows.length === 0) {
      document.querySelector('.scrollable').innerHTML =
        '<p style="padding:1rem;color:#c5221f;">Sheet data could not be loaded. Please go back and try again.</p>';
      return;
    }

    renderSheetTable(SHEET_DATA);

    // Load suggested fields into JS state
    var suggestedRaw = JSON.parse(document.getElementById('suggested-fields-json').textContent);
    fields_list = suggestedRaw.map(function (f) {
      return { key: f.key, name: f.name, type: f.type || 'text', custom: f.custom || false };
    });

    // Pre-fill existing mappings (edit mode)
    if (Object.keys(EXISTING).length > 0) {
      Object.assign(field_mappings, EXISTING);
    }

    renderFieldsList();
    updateMappedSummary();
    applyHighlights();

    // Auto-select first unmapped field
    var first = fields_list.find(function (f) { return !field_mappings[f.key]; });
    if (first) selectField(first.key);
  });

  } // end if (cfg.step === 'preview')

}());
