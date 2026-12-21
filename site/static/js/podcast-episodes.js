(function () {
  const toText = (value) => (value == null ? '' : String(value));

  const truncate = (value, max) => {
    const text = toText(value).replace(/\s+/g, ' ').trim();
    return text.length > max ? `${text.slice(0, max - 1)}...` : text;
  };

  const dateValue = (value) => {
    const date = new Date(toText(value));
    return Number.isNaN(date.getTime()) ? null : date;
  };

  const formatDate = (value) => {
    const date = dateValue(value);
    if (!date) return '';
    return [
      date.getFullYear(),
      String(date.getMonth() + 1).padStart(2, '0'),
      String(date.getDate()).padStart(2, '0'),
    ].join('-');
  };

  const episodeKey = (episode) => {
    const parts = [
      episode.id,
      episode.guid,
      episode.page_url,
      episode.audio_url,
      `${toText(episode.title)}|${toText(episode.published_at)}`,
    ];
    return toText(parts.find((part) => toText(part).trim())).trim();
  };

  const uniqueEpisodes = (episodes) => {
    const seen = new Set();
    const out = [];
    episodes.forEach((episode) => {
      if (!episode || typeof episode !== 'object') return;
      const key = episodeKey(episode);
      if (!key || seen.has(key)) return;
      seen.add(key);
      out.push({ ...episode, __key: key });
    });
    out.sort((a, b) => {
      const ad = dateValue(a.published_at);
      const bd = dateValue(b.published_at);
      if (ad && bd) return bd.getTime() - ad.getTime();
      if (bd) return 1;
      if (ad) return -1;
      return toText(a.title).localeCompare(toText(b.title));
    });
    return out;
  };

  const appendIcon = (button, className, pathData) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', className);
    svg.setAttribute('width', '18');
    svg.setAttribute('height', '18');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('fill', 'currentColor');
    svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', pathData);
    svg.appendChild(path);
    button.appendChild(svg);
  };

  const createEpisodeRow = (episode, context) => {
    const li = document.createElement('li');
    li.dataset.episodeKey = episode.__key;
    if (episode.published_at) li.dataset.publishedAt = episode.published_at;

    const button = document.createElement('button');
    button.className = 'player-btn row-play';
    button.type = 'button';
    button.setAttribute('aria-label', (context.play + ' ' + toText(episode.title)).trim());
    button.dataset.audio = toText(episode.audio_url);
    button.dataset.title = toText(episode.title);
    button.dataset.duration = toText(episode.duration);
    button.dataset.date = toText(episode.published_at);
    button.dataset.pod = context.podName;
    button.dataset.image = toText(episode.image || context.podImage);
    if (!episode.audio_url) button.disabled = true;
    appendIcon(button, 'icon-play', 'M8 5v14l11-7z');
    appendIcon(button, 'icon-pause', 'M6 5h4v14H6zM14 5h4v14h-4z');
    li.appendChild(button);

    const body = document.createElement('div');
    body.className = 'ep-body';
    const titleText = toText(episode.title || 'Untitled');
    const episodeSlug = toText(episode.id || episode.slug).trim();
    const pageUrl = toText(episode.page_url).trim()
      || (context.podId && context.podSlug && episodeSlug
        ? `/${context.podId}/${context.podSlug}/episodes/${episodeSlug}/`
        : '');
    if (pageUrl) {
      const link = document.createElement('a');
      link.className = 'ep-title';
      link.href = pageUrl;
      link.textContent = titleText;
      body.appendChild(link);
    } else {
      const title = document.createElement('span');
      title.className = 'ep-title';
      title.textContent = titleText;
      body.appendChild(title);
    }

    const meta = document.createElement('div');
    meta.className = 'ep-meta';
    meta.textContent = formatDate(episode.published_at);
    body.appendChild(meta);

    const desc = truncate(episode.description, 180);
    if (desc) {
      const descEl = document.createElement('div');
      descEl.className = 'ep-desc';
      descEl.textContent = desc;
      body.appendChild(descEl);
    }
    li.appendChild(body);
    return li;
  };

  const createYearHeading = (year) => {
    const li = document.createElement('li');
    const h = document.createElement('h3');
    h.style.margin = '1.2rem 0 .4rem 0';
    h.textContent = year;
    li.appendChild(h);
    return li;
  };

  const updateStats = (episodes) => {
    const countEl = document.getElementById('ep-count-value');
    if (countEl) countEl.textContent = String(episodes.length);
    const latestEl = document.getElementById('latest-date-value');
    if (latestEl && episodes.length) latestEl.textContent = formatDate(episodes[0].published_at);
  };

  const renderFullList = (list, episodes, context) => {
    const frag = document.createDocumentFragment();
    let currentYear = '';
    episodes.forEach((episode) => {
      const date = dateValue(episode.published_at);
      const year = date ? String(date.getFullYear()) : '';
      if (year && year !== currentYear) {
        currentYear = year;
        frag.appendChild(createYearHeading(year));
      }
      frag.appendChild(createEpisodeRow(episode, context));
    });
    list.replaceChildren(frag);
  };

  const prependMissingRows = (list, episodes, existingKeys, context) => {
    const missing = episodes.filter((episode) => !existingKeys.has(episode.__key));
    if (!missing.length) return 0;
    const frag = document.createDocumentFragment();
    missing.forEach((episode) => frag.appendChild(createEpisodeRow(episode, context)));
    list.prepend(frag);
    return missing.length;
  };

  const hydrate = async (section) => {
    const apiUrl = toText(section.dataset.apiUrl).trim();
    if (!apiUrl) return;
    const list = section.querySelector('.episodes');
    if (!list) return;
    let data;
    try {
      const response = await fetch(apiUrl, { cache: 'no-cache' });
      if (!response.ok) return;
      data = await response.json();
    } catch (_error) {
      return;
    }
    if (!data || data.version !== 1 || !Array.isArray(data.episodes)) return;
    const episodes = uniqueEpisodes(data.episodes);
    if (!episodes.length) return;

    const context = {
      play: list.dataset.play || 'Play',
      podId: toText(list.dataset.podId),
      podSlug: toText(list.dataset.podSlug),
      podName: toText(list.dataset.podName),
      podImage: toText(list.dataset.podImage),
    };
    const existingKeys = new Set(
      Array.from(list.querySelectorAll('[data-episode-key]'))
        .map((row) => toText(row.dataset.episodeKey).trim())
        .filter(Boolean)
    );
    if (episodes.length >= existingKeys.size) {
      renderFullList(list, episodes, context);
      updateStats(episodes);
    } else {
      const added = prependMissingRows(list, episodes, existingKeys, context);
      if (added) {
        const countEl = document.getElementById('ep-count-value');
        if (countEl) countEl.textContent = String(existingKeys.size + added);
        const latestEl = document.getElementById('latest-date-value');
        if (latestEl) latestEl.textContent = formatDate(episodes[0].published_at);
      }
    }
  };

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-episodes-hydrate]').forEach((section) => {
      hydrate(section);
    });
  });
})();
