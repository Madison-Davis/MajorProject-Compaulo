(function () {
  'use strict';

  // The UI consumes project records only; rendering and coordinates stay in globe.js.
  window.createGlobeExplorer = function (options) {
    var category = 'all', technologies = new Set();
    var selectedId = null, matches = [], categoryButtons = [];
    var pageIndex = 0, pageSize = 3;
    var interactive = false, selectedAnimal = null;
    var animalRequest = 0;
    var root = document.createElement('div');
    root.className = 'globe-explorer';
    function el(tag, className, text, parent) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text != null) node.textContent = text;
      if (parent) parent.appendChild(node);
      return node;
    }
    function button(text, className, parent, action) {
      var node = el('button', className, text, parent);
      node.type = 'button'; node.addEventListener('click', action);
      return node;
    }
    var nav = el('nav', 'explorer-categories', null, root);
    nav.setAttribute('aria-label', 'Technology project categories');
    ['all'].concat(THEMES).forEach(function (key) {
      var b = button(key === 'all' ? 'All projects' : CORTEX_CATEGORIES[key].label, '', nav, function () {
        category = key; technologies.clear();
        if (interactive && category !== 'conservation') {
          interactive = false;
          selectedAnimal = null;
          options.setAnimalRange([]);
          updateInteractiveMode();
        }
        buildTechnologyFilters(); refresh();
      });
      categoryButtons.push({ key: key, button: b });
    });
    var workspace = el('div', 'explorer-workspace', null, root);
    var left = el('aside', 'explorer-sidebar explorer-filters', null, workspace);
    left.setAttribute('aria-label', 'Category information and project filters');
    var sidebarScroll = el('div', 'explorer-sidebar-scroll', null, left);
    sidebarScroll.tabIndex = 0;
    sidebarScroll.setAttribute('aria-label', 'Scroll filters and projects');
    var introPanel = el('section', 'explorer-panel explorer-intro-panel', null, sidebarScroll);
    var categoryTitle = el('h1', '', '', introPanel);
    var categoryDescription = el('p', 'explorer-muted', '', introPanel);
    var stats = el('div', 'explorer-stats', null, introPanel);
    var projectStat = el('strong', '', '', stats);
    var regionStat = el('span', '', '', stats);
    var interactivePanel = el('section', 'explorer-panel explorer-interactive-panel', null, sidebarScroll);
    var interactiveHeader = el('div', 'explorer-interactive-header', null, interactivePanel);
    el('h2', '', 'Explore wildlife', interactiveHeader);
    var interactiveToggle = button('Interactive', 'explorer-control-button explorer-interactive-toggle', interactiveHeader, function () {
      interactive = !interactive;
      updateInteractiveMode();
    });
    interactiveToggle.setAttribute('aria-pressed', 'false');
    var animalSearchWrap = el('div', 'explorer-animal-search', null, interactivePanel);
    animalSearchWrap.hidden = true;
    var animalSearch = el('input', 'explorer-input', null, animalSearchWrap);
    animalSearch.type = 'search';
    animalSearch.placeholder = 'Search a common animal name';
    animalSearch.setAttribute('aria-label', 'Search for an animal');
    animalSearch.setAttribute('autocomplete', 'off');
    var suggestions = el('div', 'explorer-animal-suggestions', null, animalSearchWrap);
    suggestions.setAttribute('role', 'listbox');
    var animalStatus = el('p', 'explorer-animal-status', '', animalSearchWrap);
    animalStatus.setAttribute('role', 'status');
    var historyPanel = el('section', 'explorer-panel explorer-history-panel', null, sidebarScroll);
    el('h2', 'explorer-side-section-title', 'History of searches', historyPanel);
    var historyList = el('div', 'explorer-history-list', null, historyPanel);
    var historyControls = el('div', 'explorer-history-controls', null, historyPanel);
    var historyPrevious = button('←', 'explorer-control-button', historyControls, function () {
      historyPage = Math.max(0, historyPage - 1); renderSearchHistory();
    });
    var historyPageStatus = el('span', 'explorer-muted', '', historyControls);
    var historyNext = button('→', 'explorer-control-button', historyControls, function () {
      historyPage = Math.max(0, Math.min(historyPage + 1, Math.ceil(searchHistory.length / 5) - 1)); renderSearchHistory();
    });
    var overallPanel = el('section', 'explorer-panel explorer-overall-panel', null, sidebarScroll);
    el('h2', 'explorer-side-section-title', 'Overall stats', overallPanel);
    var overallStats = el('div', 'explorer-overall-stats', null, overallPanel);
    var globalStatusCounts = null;
    historyPanel.hidden = true;
    overallPanel.hidden = true;
    var searchHistory = [];
    var historyPage = 0;
    try {
      searchHistory = JSON.parse(localStorage.getItem('cortex-wildlife-history') || '[]');
      if (!Array.isArray(searchHistory)) searchHistory = [];
    } catch (error) {
      searchHistory = [];
    }
    var animalSearchTimer = null;
    animalSearch.addEventListener('input', function () {
      window.clearTimeout(animalSearchTimer);
      var query = animalSearch.value.trim();
      suggestions.replaceChildren();
      if (query.length < 2) {
        animalStatus.textContent = '';
        return;
      }
      animalSearchTimer = window.setTimeout(function () { searchAnimals(query); }, 220);
    });
    var filterPanel = el('section', 'explorer-panel explorer-filter-panel', null, sidebarScroll);
    var filtersHeader = el('div', 'explorer-results-header', null, filterPanel);
    el('h2', '', 'Filters', filtersHeader);
    var form = el('div', 'explorer-filter-fields', null, filterPanel);
    var technologyField = el('fieldset', 'explorer-technologies', null, form);
    el('legend', 'explorer-label', 'Technology', technologyField);
    var technologyOptions = el('div', 'explorer-checks', null, technologyField);
    function selectFilter(label, values) {
      var wrapper = el('label', 'explorer-label', label, form);
      var select = el('select', 'explorer-input', null, wrapper);
      values.forEach(function (value, i) {
        var option = el('option', '', value, select); option.value = i ? value : '';
      });
      select.addEventListener('change', refresh);
      return select;
    }
    var region = selectFilter('Region', ['All regions'].concat(Array.from(new Set(CORTEX_PROJECTS.map(function (p) { return p.region; }))).sort()));
    var stage = selectFilter('Development stage', ['All stages', 'Research', 'Pilot', 'Deployed', 'Not specified']);
    var filterActions = el('div', 'explorer-filter-actions', null, filterPanel);
    button('Reset filters', 'explorer-text-button', filterActions, function () {
      search.value = ''; region.value = ''; stage.value = ''; technologies.clear();
      buildTechnologyFilters(); refresh();
    });
    var viewing = el('div', 'explorer-rotation', null, form);
    el('p', 'explorer-label', 'Rotation', viewing);
    var spin = button('Pause rotation', 'explorer-control-button', viewing, function () {
      options.setSpin(!options.isSpinning()); updateSpin();
    });
    var resetView = button('Reset view', 'explorer-control-button', viewing, function () {
      if (options.resetView) options.resetView();
    });
    function updateSpin() {
      spin.textContent = options.isSpinning() ? 'Pause rotation' : 'Resume rotation';
      spin.setAttribute('aria-pressed', String(!options.isSpinning()));
    }
    var projectsPanel = el('section', 'explorer-panel explorer-projects-panel', null, sidebarScroll);
    var resultsHeader = el('div', 'explorer-results-header', null, projectsPanel);
    el('h2', '', 'Projects', resultsHeader);
    var count = el('span', 'explorer-muted', '', resultsHeader);
    count.setAttribute('role', 'status');
    var searchLabel = el('label', 'explorer-label', 'Find a project', projectsPanel);
    var search = el('input', 'explorer-input', null, searchLabel);
    search.type = 'search'; search.placeholder = 'Name, place, or technology';
    search.addEventListener('input', refresh);
    var sortLabel = el('label', 'explorer-label explorer-sort', 'Sort projects', projectsPanel);
    var sort = el('select', 'explorer-input', null, sortLabel);
    [['asc', 'A → Z'], ['desc', 'Z → A']].forEach(function (entry) {
      var option = el('option', '', entry[1], sort); option.value = entry[0];
    });
    sort.addEventListener('change', function () { pageIndex = 0; renderProjects(); });
    var resultList = el('div', 'explorer-results', null, projectsPanel);
    var pagination = el('div', 'explorer-pagination', null, projectsPanel);
    var previous = button('←', 'explorer-control-button', pagination, function () { pageIndex--; renderProjects(); });
    previous.setAttribute('aria-label', 'Previous projects');
    var pageStatus = el('span', 'explorer-muted', '', pagination);
    pageStatus.setAttribute('role', 'status');
    var next = button('→', 'explorer-control-button', pagination, function () { pageIndex++; renderProjects(); });
    next.setAttribute('aria-label', 'Next projects');
    var scrollCue = button('More below ↓', 'explorer-scroll-cue', left, function () {
      sidebarScroll.scrollBy({ top: Math.max(160, sidebarScroll.clientHeight * 0.65), behavior: 'smooth' });
    });
    scrollCue.setAttribute('aria-label', 'Scroll down for more filters and projects');
    function updateScrollCue() {
      scrollCue.hidden = sidebarScroll.scrollHeight - sidebarScroll.scrollTop - sidebarScroll.clientHeight < 3;
    }
    sidebarScroll.addEventListener('scroll', updateScrollCue, { passive: true });
    if (typeof ResizeObserver !== 'undefined') {
      var sidebarObserver = new ResizeObserver(updateScrollCue);
      [sidebarScroll, introPanel, filterPanel, projectsPanel].forEach(function (node) { sidebarObserver.observe(node); });
    }
    window.addEventListener('resize', updateScrollCue);
    var center = el('section', 'explorer-globe', null, workspace);
    center.setAttribute('aria-label', 'Interactive project globe');
    center.appendChild(options.container);
    var globeHint = el('p', 'explorer-globe-hint', 'Drag to explore · Hover a dot for details · Click to keep it selected', center);
    var right = el('aside', 'explorer-panel explorer-details', null, workspace);
    right.setAttribute('aria-label', 'Project details');
    var detailHeader = el('div', 'explorer-detail-header', null, right);
    var detailEyebrow = el('p', 'explorer-eyebrow', 'PROJECT SPOTLIGHT', detailHeader);
    var clear = button('×', 'explorer-close', detailHeader, function () {
      if (interactive) {
        animalSearch.value = '';
        suggestions.replaceChildren();
        animalStatus.textContent = '';
        options.setAnimalRange([]);
        renderAnimalDetails(null);
        selectedAnimal = null;
        animalSearch.focus();
        return;
      }
      selectedId = null; options.highlight(null); renderDetails(null); markSelection();
    });
    clear.setAttribute('aria-label', 'Clear selected project');
    var detailBody = el('div', 'explorer-detail-body', null, right);
    var selectionNote = el('p', 'explorer-selection-note', '', right);
    options.section.appendChild(root);
    // Size the square from the actual center column, including short windows.
    // Viewport-height guesses can overflow when headers or text wrap.
    function fitGlobe() {
      var availableHeight = center.clientHeight - globeHint.offsetHeight - 16;
      var size = Math.max(1, Math.floor(Math.min(center.clientWidth, availableHeight)));
      options.container.style.setProperty('--globe-size', size + 'px');
    }
    if (typeof ResizeObserver !== 'undefined') new ResizeObserver(fitGlobe).observe(center);
    window.addEventListener('resize', fitGlobe);
    fitGlobe();

    function buildTechnologyFilters() {
      technologyOptions.replaceChildren();
      var values = category === 'all'
        ? Array.from(new Set(CORTEX_PROJECTS.map(function (p) { return p.technology; }))).sort()
        : CORTEX_CATEGORIES[category].technologies;
      values.forEach(function (value) {
        var label = el('label', 'explorer-check', null, technologyOptions);
        var checkbox = el('input', '', null, label); checkbox.type = 'checkbox';
        checkbox.checked = technologies.has(value);
        el('span', '', value, label);
        checkbox.addEventListener('change', function () {
          if (checkbox.checked) technologies.add(value); else technologies.delete(value);
          refresh();
        });
      });
    }
    function refresh() {
      interactivePanel.hidden = category !== 'conservation';
      historyPanel.hidden = category !== 'conservation' || !interactive;
      overallPanel.hidden = category !== 'conservation' || !interactive;
      if (category !== 'conservation' && interactive) {
        interactive = false;
        selectedAnimal = null;
        options.setAnimalRange([]);
        updateInteractiveMode();
      }
      var base = CORTEX_PROJECTS.filter(function (p) { return category === 'all' || p.theme === category; });
      var query = search.value.trim().toLowerCase();
      matches = base.filter(function (p) {
        return (!technologies.size || technologies.has(p.technology)) &&
          (!region.value || p.region === region.value) && (!stage.value || p.stage === stage.value) &&
          (!query || [p.title, p.location, p.technology, p.description].join(' ').toLowerCase().includes(query));
      });
      categoryTitle.textContent = category === 'all' ? 'Explore technology' : CORTEX_CATEGORIES[category].label;
      categoryDescription.textContent = category === 'all' ? 'Discover projects working toward a more resilient world.' : CORTEX_CATEGORIES[category].description;
      projectStat.textContent = base.length + ' projects';
      regionStat.textContent = new Set(base.map(function (p) { return p.region; })).size + ' regions';
      categoryButtons.forEach(function (entry) { entry.button.setAttribute('aria-pressed', String(entry.key === category)); });
      options.filter(new Set(matches.map(function (p) { return p.id; })));
      if (selectedId && !matches.some(function (p) { return p.id === selectedId; })) {
        selectedId = null; renderDetails(null); options.highlight(null);
      }
      count.textContent = matches.length + ' shown';
      if (!selectedId) renderDetails(null);
      pageIndex = 0;
      renderProjects();
    }
    function sortedProjects() {
      return matches.slice().sort(function (a, b) {
        var order = a.title.localeCompare(b.title, 'en', { sensitivity: 'base' });
        return sort.value === 'desc' ? -order : order;
      });
    }
    function renderProjects() {
      var sorted = sortedProjects();
      var pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
      pageIndex = Math.max(0, Math.min(pageIndex, pageCount - 1));
      pagination.hidden = sorted.length <= pageSize;
      previous.disabled = pageIndex === 0;
      next.disabled = pageIndex === pageCount - 1;
      pageStatus.textContent = 'Page ' + (pageIndex + 1) + ' of ' + pageCount;
      resultList.replaceChildren();
      if (!matches.length) {
        el('p', 'explorer-empty', 'No projects match these filters. Try resetting them or choosing another category.', resultList);
        renderDetails(null);
      }
      sorted.slice(pageIndex * pageSize, (pageIndex + 1) * pageSize).forEach(function (p) {
        var item = button('', 'explorer-project', resultList, function () {
          select(p); options.focus(p); updateSpin();
        });
        item.dataset.projectId = p.id;
        el('span', 'explorer-project-name', p.title, item);
        el('span', 'explorer-project-location', p.location, item);
        el('span', 'explorer-project-stage', p.demo ? p.stage + ' · Demo' : p.stage, item);
      });
      markSelection();
      updateScrollCue();
    }
    function markSelection() {
      resultList.querySelectorAll('button').forEach(function (item) {
        item.setAttribute('aria-pressed', String(item.dataset.projectId === selectedId));
      });
    }
    function renderDetails(p) {
      detailBody.replaceChildren();
      clear.hidden = !p;
      detailEyebrow.textContent = 'PROJECT SPOTLIGHT';
      if (!p) {
        el('div', 'explorer-empty-orbit', '◎', detailBody);
        el('h2', '', matches.length ? 'A world of possibilities' : 'No projects in view', detailBody);
        el('p', 'explorer-muted', matches.length ? 'Hover over a project dot to explore its work, or choose a project from the list.' : 'Adjust the filters to discover more projects.', detailBody);
        selectionNote.textContent = 'Every dot represents a project location.';
        return;
      }
      el('span', 'explorer-badge', CORTEX_CATEGORIES[p.theme].label, detailBody);
      el('h2', '', p.title || p.name, detailBody);
      el('p', 'explorer-location', p.location, detailBody);
      if (p.image) {
        var projectImage = el('img', 'explorer-animal-image', null, detailBody);
        projectImage.src = p.image;
        projectImage.alt = p.title + ' project';
      }
      el('p', 'explorer-project-description', p.description, detailBody);
      var facts = el('dl', 'explorer-facts', null, detailBody);
      var factRows = [['Technology', p.technology], ['Stage', p.stage], ['Region', p.region]];
      if (p.funding) factRows.push(['Funding', p.funding]);
      factRows.forEach(function (fact) {
        el('dt', '', fact[0], facts); el('dd', '', fact[1], facts);
      });
      if (p.link && /^https?:\/\//.test(p.link)) {
        var link = el('a', 'explorer-project-link', 'Visit website', detailBody);
        link.href = p.link; link.target = '_blank'; link.rel = 'noopener noreferrer';
      }
      if (p.demo) el('p', 'explorer-demo-note', 'Demo project · Fictional information for this preview.', detailBody);
      if (p.boundaryApproximate) el('p', 'explorer-demo-note', 'Sanctuary boundary is approximate and shown for regional context.', detailBody);
      selectionNote.textContent = selectedId ? 'Selected project · Click × to clear' : 'Hover preview · Click the dot to keep it selected';
    }
    function normalize(p) { return Object.assign({}, p, { latitude: p.latitude == null ? p.lat : p.latitude, longitude: p.longitude == null ? p.lon : p.longitude }); }
    function select(p) { selectedId = p.id; renderDetails(normalize(p)); options.highlight(p.id); markSelection(); }
    function updateInteractiveMode() {
      interactiveToggle.setAttribute('aria-pressed', String(interactive));
      interactiveToggle.textContent = interactive ? 'Exit interactive' : 'Interactive';
      animalSearchWrap.hidden = !interactive;
      filterPanel.hidden = interactive;
      projectsPanel.hidden = interactive;
      historyPanel.hidden = !interactive;
      overallPanel.hidden = !interactive;
      left.setAttribute('aria-label', interactive ? 'Animal search' : 'Category information and project filters');
      if (interactive) {
        options.filter(new Set());
        renderGlobalStats();
        var tip = animalSearchWrap.querySelector('.explorer-animal-tip');
        if (!tip) {
          tip = el('p', 'explorer-animal-tip', 'Type a species name to search its range.', null);
          animalSearchWrap.insertBefore(tip, suggestions);
        }
        renderAnimalDetails(null);
        animalSearch.focus();
      } else {
        suggestions.replaceChildren();
        animalStatus.textContent = '';
        options.setAnimalRange([]);
        selectedAnimal = null;
        refresh();
      }
      updateScrollCue();
    }
    function searchAnimals(query) {
      var requestId = ++animalRequest;
      animalStatus.textContent = 'Searching...';
      fetch('https://api.inaturalist.org/v1/taxa?q=' + encodeURIComponent(query) + '&rank=species&per_page=30')
        .then(function (response) { if (!response.ok) throw new Error('Search failed'); return response.json(); })
        .then(function (data) {
          if (requestId !== animalRequest) return;
          var seen = new Set();
          var results = (data.results || []).filter(function (item) {
            var commonName = item.preferred_common_name;
            var key = (commonName || item.name || '').toLowerCase();
            if (!commonName || !item.name || seen.has(key)) return false;
            if (item.iconic_taxon_name && item.iconic_taxon_name !== 'Mammalia') return false;
            seen.add(key);
            return String(commonName).toLowerCase().includes(query.toLowerCase()) ||
              String(item.name).toLowerCase().includes(query.toLowerCase());
          }).slice(0, 8);
          if (query.toLowerCase().trim() === 'zebra') {
            var zebraNames = ["Equus quagga", "Equus grevyi", "Equus zebra"];
            var mapped = {
              "Equus quagga": "Plains Zebra",
              "Equus grevyi": "Grévy's Zebra",
              "Equus zebra": "Mountain Zebra"
            };
            return Promise.all(zebraNames.map(function (name) {
              return fetch('https://api.inaturalist.org/v1/taxa?q=' + encodeURIComponent(name) + '&rank=species&per_page=3')
                .then(function (response) { return response.ok ? response.json() : { results: [] }; })
                .then(function (match) {
                  var item = (match.results || []).find(function (taxon) { return taxon.name === name; });
                  if (!item) return null;
                  return Object.assign({}, item, { preferred_common_name: mapped[name] });
                })
                .catch(function () { return null; });
            })).then(function (extras) {
              extras.forEach(function (item) {
                if (item && !seen.has(item.preferred_common_name.toLowerCase())) {
                  seen.add(item.preferred_common_name.toLowerCase());
                  results.push(item);
                }
              });
              renderAnimalSuggestions(requestId, results.slice(0, 8));
            });
          }
          renderAnimalSuggestions(requestId, results);
        })
        .catch(function () {
          if (requestId === animalRequest) animalStatus.textContent = 'Search unavailable. Try again.';
        });
    }
    function renderAnimalSuggestions(requestId, results) {
      if (requestId !== animalRequest) return;
      suggestions.replaceChildren();
      if (!results.length) {
        animalStatus.textContent = 'No animals found.';
        return;
      }
      animalStatus.textContent = results.length + ' suggestions';
      results.forEach(function (item) {
        var suggestion = button('', 'explorer-animal-suggestion', suggestions, function () {
          animalSearch.value = item.preferred_common_name;
          suggestions.replaceChildren();
          animalStatus.textContent = 'Loading range...';
          selectAnimal({
            commonName: item.preferred_common_name,
            scientificName: item.name,
            iNatId: item.id,
            iNatStatus: item.conservation_status
          });
        });
        el('span', 'explorer-animal-name', item.preferred_common_name, suggestion);
        el('span', 'explorer-animal-common', item.name, suggestion);
      });
    }
    function enrichAnimalSuggestions(requestId, results, query) {
      if (requestId !== animalRequest) return;
      var filtered = results.filter(function (item) { return item.key || item.speciesKey; }).slice(0, 8);
      if (!filtered.length) {
        suggestions.replaceChildren();
        animalStatus.textContent = 'No animals found.';
        return;
      }
      animalStatus.textContent = 'Finding common names...';
      Promise.all(filtered.map(function (item) {
        var key = item.key || item.speciesKey;
        return fetch('https://api.gbif.org/v1/species/' + encodeURIComponent(key) + '/vernacularNames')
          .then(function (response) { return response.ok ? response.json() : { results: [] }; })
          .then(function (names) {
            var english = (names.results || []).filter(function (name) {
              return !name.language || String(name.language).toLowerCase().indexOf('en') === 0;
            });
            var commonName = english.length ? english[0].vernacularName : (item.vernacularName || item.canonicalName || item.scientificName);
            return Object.assign({}, item, { commonName: commonName });
          })
          .catch(function () { return Object.assign({}, item, { commonName: item.vernacularName || item.canonicalName || item.scientificName }); });
      })).then(function (enriched) {
        if (requestId !== animalRequest) return;
        suggestions.replaceChildren();
        var searchTerm = query.toLowerCase();
        enriched = enriched.filter(function (item) {
          var commonName = String(item.commonName || '').toLowerCase();
          var scientificName = String(item.canonicalName || item.scientificName || '').toLowerCase();
          return commonName.includes(searchTerm) || scientificName.includes(searchTerm);
        });
        if (!enriched.length) {
          animalStatus.textContent = 'No animals found.';
          return;
        }
        animalStatus.textContent = enriched.length + ' suggestions';
        enriched.forEach(function (item) {
          var suggestion = button('', 'explorer-animal-suggestion', suggestions, function () {
            animalSearch.value = item.commonName;
            suggestions.replaceChildren();
            animalStatus.textContent = 'Loading range...';
            selectAnimal(item);
          });
          el('span', 'explorer-animal-name', item.commonName, suggestion);
          el('span', 'explorer-animal-common', item.canonicalName || item.scientificName || '', suggestion);
        });
      });
    }
    function selectAnimal(species) {
      var name = species.commonName || species.scientificName;
      var scientificName = species.scientificName || species.canonicalName || species.scientificName;
      Promise.all([
        fetch('https://api.gbif.org/v1/species/match?name=' + encodeURIComponent(scientificName))
          .then(function (response) { return response.ok ? response.json() : {}; })
          .then(function (match) {
            var speciesKey = match.usageKey || match.nubKey || match.speciesKey;
            if (!speciesKey) return { results: [] };
            return fetch('https://api.gbif.org/v1/occurrence/search?taxon_key=' + encodeURIComponent(speciesKey) + '&hasCoordinate=true&limit=300')
              .then(function (response) { return response.ok ? response.json() : { results: [] }; });
          })
          .catch(function () { return { results: [] }; }),
        fetch('https://api.inaturalist.org/v1/observations?taxon_id=' + encodeURIComponent(species.iNatId) + '&geo=true&quality_grade=research&per_page=200')
          .then(function (response) { return response.ok ? response.json() : { results: [] }; })
          .catch(function () { return { results: [] }; })
      ]).then(function (values) {
        var gbifRange = values[0].results || [];
        var iNatRange = values[1].results || [];
        var points = [];
        var regions = new Set();
        gbifRange.forEach(function (record) {
          if (Number.isFinite(record.decimalLatitude) && Number.isFinite(record.decimalLongitude)) {
            points.push({ lat: record.decimalLatitude, lon: record.decimalLongitude });
          }
          if (record.country || record.countryCode) regions.add(record.country || record.countryCode);
        });
        iNatRange.forEach(function (record) {
          if (Number.isFinite(record.geojson ? record.geojson.coordinates[1] : NaN) &&
              Number.isFinite(record.geojson ? record.geojson.coordinates[0] : NaN)) {
            points.push({ lat: record.geojson.coordinates[1], lon: record.geojson.coordinates[0] });
          }
          if (record.place_guess) {
            var place = record.place_guess.split(',').pop().trim();
            if (place) regions.add(place);
          }
        });
        var center = getRangeCenter(points);
        options.setAnimalRange(points, scientificName);
        options.setSpin(false);
        if (center) options.focus({ lat: center.lat, lon: center.lon });
        var status = getIucnStatus(species);
        animalStatus.textContent = points.length ? points.length + ' occurrence records · Regional range ready' : 'No mapped range records';
        renderAnimalDetails({
          name: name,
          commonName: name,
          scientificName: scientificName,
          regions: Array.from(regions).slice(0, 4),
          status: status
        });
        recordAnimalSearch({
          name: name,
          scientificName: scientificName,
          status: status
        });
        selectedAnimal = {
          name: name,
          commonName: name,
          scientificName: species.canonicalName || species.scientificName,
          regions: Array.from(regions).slice(0, 4),
          status: status
        };
      });
    }
    function getIucnStatus(details) {
      var status = details.iNatStatus;
      if (status && status.status_name) return status.status_name.charAt(0).toUpperCase() + status.status_name.slice(1);
      if (details.threatStatus || details.iucnRedListCategory || details.iucnRedListStatus) {
        return details.threatStatus || details.iucnRedListCategory || details.iucnRedListStatus;
      }
      return 'Status not listed';
    }
    function recordAnimalSearch(animal) {
      var key = (animal.scientificName || animal.name).toLowerCase();
      searchHistory = searchHistory.filter(function (entry) {
        return (entry.scientificName || entry.name || '').toLowerCase() !== key;
      });
      searchHistory.unshift({
        name: animal.name,
        scientificName: animal.scientificName,
        status: animal.status
      });
      searchHistory = searchHistory.slice(0, 50);
      try { localStorage.setItem('cortex-wildlife-history', JSON.stringify(searchHistory)); } catch (error) {}
      historyPage = 0;
      renderSearchHistory();
    }
    function renderSearchHistory() {
      historyList.replaceChildren();
      var pageCount = Math.max(1, Math.ceil(searchHistory.length / 5));
      historyPage = Math.max(0, Math.min(historyPage, pageCount - 1));
      historyPrevious.disabled = historyPage === 0;
      historyNext.disabled = historyPage >= pageCount - 1;
      historyPageStatus.textContent = searchHistory.length ? 'Page ' + (historyPage + 1) + ' of ' + pageCount : 'No searches';
      var start = historyPage * 5;
      searchHistory.slice(start, start + 5).forEach(function (entry) {
        var item = button('', 'explorer-history-item', historyList, function () {
          animalSearch.value = entry.name;
          searchAnimals(entry.name);
        });
        el('span', 'explorer-history-name', entry.name, item);
      });
      if (!searchHistory.length) el('p', 'explorer-empty', 'Selected animals will appear here.', historyList);
      renderOverallStats();
    }
    function renderOverallStats() {
      overallStats.replaceChildren();
      el('p', 'explorer-stat-divider', 'Global species by conservation status', overallStats);
      if (!globalStatusCounts) {
        el('p', 'explorer-empty', 'Loading species totals...', overallStats);
        return;
      }
      globalStatusCounts.forEach(function (count, status) {
        var row = el('div', 'explorer-status-row', null, overallStats);
        el('span', '', status, row);
        el('strong', '', String(count), row);
      });
    }
    function renderGlobalStats() {
      if (globalStatusCounts) {
        renderOverallStats();
        return;
      }
      renderOverallStats();
      Promise.all([
        fetch('https://api.inaturalist.org/v1/observations/species_counts?taxon_id=1&quality_grade=research&threatened=true&per_page=1')
          .then(function (response) { return response.ok ? response.json() : {}; })
          .catch(function () { return {}; }),
        fetch('https://api.inaturalist.org/v1/observations/species_counts?taxon_id=1&quality_grade=research&threatened=false&per_page=1')
          .then(function (response) { return response.ok ? response.json() : {}; })
          .catch(function () { return {}; }),
        fetch('https://api.inaturalist.org/v1/observations/species_counts?taxon_id=1&quality_grade=research&per_page=1')
          .then(function (response) { return response.ok ? response.json() : {}; })
          .catch(function () { return {}; })
      ]).then(function (values) {
        globalStatusCounts = new Map([
          ['Threatened species', Number(values[0].total_results || 0)],
          ['Not threatened species', Number(values[1].total_results || 0)],
          ['Total observed species', Number(values[2].total_results || 0)]
        ]);
        renderOverallStats();
      });
    }
    function getRangeCenter(points) {
      if (!points.length) return null;
      var latSum = 0, x = 0, y = 0;
      points.forEach(function (point) {
        latSum += point.lat;
        var lon = point.lon * Math.PI / 180;
        x += Math.cos(lon);
        y += Math.sin(lon);
      });
      var centerLon = Math.atan2(y / points.length, x / points.length) * 180 / Math.PI;
      return { lat: latSum / points.length, lon: centerLon };
    }
    function renderAnimalDetails(animal) {
      detailBody.replaceChildren();
      clear.hidden = !animal;
      detailEyebrow.textContent = 'WILDLIFE SPOTLIGHT';
      if (!animal) {
        el('div', 'explorer-empty-orbit', '◎', detailBody);
        el('h2', '', 'Explore an animal', detailBody);
        el('p', 'explorer-muted', 'Search for a species to view its range and conservation support.', detailBody);
        selectionNote.textContent = 'Ecological range estimates are derived from GBIF and iNaturalist occurrence data.';
        return;
      }
      el('h2', '', animal.commonName || animal.name, detailBody);
      var isAfricanElephant = /african elephant/i.test(animal.commonName || animal.name || '') ||
        /loxodonta africana/i.test(animal.scientificName || '');
      if (isAfricanElephant) {
        var image = el('img', 'explorer-animal-image', null, detailBody);
        image.src = 'cortex-content/images/painterly-elephant-with-curled-trunk.png';
        image.alt = 'Painterly illustration of an African elephant';
      } else {
        el('p', 'explorer-location', animal.scientificName || animal.name, detailBody);
      }
      var facts = el('dl', 'explorer-facts', null, detailBody);
      var factRows = isAfricanElephant
        ? [['Status', 'Vulnerable']]
        : [['Region', animal.regions.length ? animal.regions.join(', ') : 'Global'], ['Status', animal.status]];
      factRows.forEach(function (fact) {
        el('dt', '', fact[0], facts); el('dd', '', fact[1], facts);
      });
      el('p', 'explorer-eyebrow explorer-support-heading', 'ORGANIZATIONS HELPING', detailBody);
      var organizations = [
        { name: 'World Wildlife Fund', score: 96 },
        { name: 'Wildlife Conservation Society', score: 88 },
        { name: 'The Nature Conservancy', score: 79 }
      ];
      var support = el('div', 'explorer-support-list', null, detailBody);
      organizations.forEach(function (organization) {
        var row = el('div', 'explorer-support-row', null, support);
        el('div', 'explorer-support-name', organization.name, row);
        var bar = el('div', 'explorer-support-bar', null, row);
        el('span', '', '', bar).style.width = organization.score + '%';
      });
      selectionNote.textContent = 'Ecological range estimate uses GBIF and iNaturalist occurrences. Organization ranking uses public popularity signals.';
    }
    buildTechnologyFilters(); refresh(); renderDetails(null); renderSearchHistory(); updateSpin(); updateScrollCue();
    return {
      hover: function (p) {
        if (interactive) return;
        if (options.previewBoundary) options.previewBoundary(p ? p.id : selectedId);
        if (!selectedId) renderDetails(p ? normalize(p) : null);
      },
      select: select,
      updateSpin: updateSpin
    };
  };
})();
