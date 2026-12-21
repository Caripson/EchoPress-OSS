document.addEventListener('DOMContentLoaded', () => {
  const updateLocalCountryLinks = () => {
    const countryLinks = document.querySelectorAll('[data-country-weight][data-current-weight]');
    const currentPort = Number(window.location.port);
    const isLocalHost = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
    if (!countryLinks.length || !isLocalHost || !currentPort) return;

    countryLinks.forEach((link) => {
      const targetWeight = Number(link.dataset.countryWeight);
      const currentWeight = Number(link.dataset.currentWeight);
      if (!Number.isFinite(targetWeight) || !Number.isFinite(currentWeight)) return;
      const targetPort = currentPort + (targetWeight - currentWeight);
      link.href = `${window.location.protocol}//${window.location.hostname}:${targetPort}/`;
    });
  };
  updateLocalCountryLinks();

  const countryMenus = document.querySelectorAll('[data-country-menu]');
  if (countryMenus.length) {
    countryMenus.forEach((menu) => {
      menu.addEventListener('toggle', () => {
        if (!menu.open) return;
        countryMenus.forEach((other) => {
          if (other !== menu) other.open = false;
        });
      });
    });
    document.addEventListener('click', (event) => {
      countryMenus.forEach((menu) => {
        if (menu.open && !menu.contains(event.target)) menu.open = false;
      });
    });
    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      countryMenus.forEach((menu) => {
        menu.open = false;
      });
    });
  }

  // Transparent header on pages with a hero up top
  const header = document.querySelector('header');
  const root = document.documentElement;
  // Keep CSS var for header height updated
  const setHeaderH = () => {
    const h = header ? header.offsetHeight : 56;
    root.style.setProperty('--header-h', h + 'px');
  };
  setHeaderH();
  const hasHero = document.querySelector('.home-hero, .pod-hero-band, .cover-hero, .page-hero');
  const updateHeader = () => {
    if (!header) return;
    const y = window.scrollY || window.pageYOffset || 0;
    if (hasHero) {
      const rect = hasHero.getBoundingClientRect();
      const heroBottom = rect.top + window.scrollY + rect.height;
      if (y < heroBottom - 60) {
        document.body.classList.add('allow-transparent');
      } else {
        document.body.classList.remove('allow-transparent');
      }
    }
  };
  updateHeader();
  window.addEventListener('scroll', updateHeader, { passive: true });
  window.addEventListener('resize', updateHeader);
  window.addEventListener('resize', setHeaderH);
  window.addEventListener('load', setHeaderH);
  const bar = document.querySelector('.player-bar');
  // Media Session helpers (iOS/Android lock screen artwork & metadata)
  const hasMS = typeof navigator !== 'undefined' && 'mediaSession' in navigator;
  const imgType = (url) => {
    if (/\.webp$/i.test(url)) return 'image/webp';
    if (/\.svg$/i.test(url)) return 'image/svg+xml';
    return /\.png$/i.test(url) ? 'image/png' : 'image/jpeg';
  };
  const resizeArtwork = (url, size) => {
    if (!url) return url;
    try {
      // Replace Apple image size segment like /600x600bb. -> /{size}x{size}bb.
      return url.replace(/\/(\d{2,4})x(\d{2,4})(bb)?\./, `/${size}x${size}$3.`);
    } catch { return url; }
  };
  const setMediaMeta = (title, artist, img) => {
    if (!hasMS) return;
    const sizes = [96, 128, 192, 256, 384, 512];
    const artwork = img ? sizes.map((s) => ({ src: resizeArtwork(img, s), sizes: `${s}x${s}`, type: imgType(img) })) : [];
    try {
      navigator.mediaSession.metadata = new MediaMetadata({ title: title || '', artist: artist || '', album: artist || '', artwork });
    } catch {}
  };
  const currentCover = () => {
    // Prefer player-cover; fallback to og:image
    const pc = bar && bar.querySelector('.player-cover');
    const src = pc && pc.getAttribute('src');
    if (src) return src;
    const og = document.querySelector('meta[property="og:image"]');
    const ogc = og && og.getAttribute('content');
    return ogc || '';
  };
  if (bar) {

    // Progress handling
    const audio = bar.querySelector('audio');
    const btn = bar.querySelector('.player-btn');
    const muteBtn = bar.querySelector('.mute-btn');
    const vol = bar.querySelector('.vol-range');
    const progress = bar.querySelector('.progress');
    const fill = bar.querySelector('.progress-fill');
    const knob = bar.querySelector('.progress-knob');
    const tCur = bar.querySelector('.t-current');
    const tDur = bar.querySelector('.t-duration');
    const speedWrap = bar.querySelector('.speed-control');
    const speedBtn = bar.querySelector('.speed-btn');
    const speedLabel = bar.querySelector('.speed-label');
    const speedPopover = bar.querySelector('.speed-popover');
    const speedOpts = bar.querySelectorAll('.speed-opt');
    const fmt = (sec) => {
      if (!isFinite(sec)) return '0:00';
      const s = Math.floor(sec % 60).toString().padStart(2, '0');
      const m = Math.floor((sec / 60) % 60).toString();
      const h = Math.floor(sec / 3600);
      return h > 0 ? `${h}:${m.padStart(2,'0')}:${s}` : `${m}:${s}`;
    };
    const formatRate = (rate) => `${String(rate).replace(/\.0$/, '')}x`;
    const readSavedRate = () => {
      try {
        const rate = parseFloat(localStorage.getItem('podrin-playback-rate') || '1');
        return Number.isFinite(rate) && rate > 0 ? rate : 1;
      } catch {
        return 1;
      }
    };
    let preferredPlaybackRate = readSavedRate();
    const updateSpeedUi = (rate) => {
      const label = formatRate(rate);
      if (speedLabel) speedLabel.textContent = label;
      if (speedBtn) {
        speedBtn.setAttribute('aria-label', `Uppspelningshastighet ${label}`);
        speedBtn.setAttribute('title', `Uppspelningshastighet ${label}`);
      }
      speedOpts.forEach((opt) => {
        const optionRate = parseFloat(opt.getAttribute('data-rate') || '1');
        const selected = Number.isFinite(optionRate) && Math.abs(optionRate - rate) < 0.001;
        opt.classList.toggle('is-selected', selected);
        opt.setAttribute('aria-pressed', selected ? 'true' : 'false');
      });
    };
    const setPlaybackRate = (rate, persist = false) => {
      if (!Number.isFinite(rate) || rate <= 0) return;
      preferredPlaybackRate = rate;
      if (audio) {
        try {
          audio.defaultPlaybackRate = rate;
          audio.playbackRate = rate;
        } catch {}
      }
      updateSpeedUi(rate);
      if (persist) {
        try { localStorage.setItem('podrin-playback-rate', String(rate)); } catch {}
      }
    };
    const sourceEl = audio ? audio.querySelector('source') : null;
    const playerControls = bar.querySelectorAll('.seek-btn, .player-btn, .speed-btn, .mute-btn, .vol-range');
    const getAudioSrc = () => {
      if (!audio) return '';
      return audio.currentSrc || audio.getAttribute('src') || (sourceEl && sourceEl.getAttribute('src')) || '';
    };
    const setControlsEnabled = (enabled) => {
      playerControls.forEach((control) => {
        control.disabled = !enabled;
      });
    };
    const setPlayerError = (error) => {
      if (!error) {
        bar.removeAttribute('data-player-error');
        return;
      }
      const message = [error.name, error.message].filter(Boolean).join(': ') || String(error);
      bar.setAttribute('data-player-error', message.slice(0, 180));
    };
    const setBtnState = () => {
      if (!(btn && audio)) return;
      btn.classList.toggle('is-playing', !audio.paused && !audio.ended);
    };
    const setDurationText = (duration) => {
      const value = duration || '0:00';
      if (tDur) tDur.textContent = value;
      const tDurInline = bar.querySelector('.t-duration-inline');
      if (tDurInline) tDurInline.textContent = value;
    };
    const resetProgress = (duration) => {
      if (fill) fill.style.width = '0%';
      if (knob) knob.style.left = '0%';
      if (tCur) tCur.textContent = '0:00';
      const tCurInline = bar.querySelector('.t-current-inline');
      if (tCurInline) tCurInline.textContent = '0:00';
      setDurationText(duration || '0:00');
    };
    const applyMeta = () => {
      try {
        const episodeText = bar.querySelector('.ep-text');
        const t = (episodeText?.dataset.orig || episodeText?.textContent || '').trim();
        const p = (bar.querySelector('.pod-name')?.textContent || '').trim();
        const img = currentCover();
        setMediaMeta(t, p, img);
      } catch {}
    };
    const setAudioSource = (src, duration) => {
      if (!(audio && src)) return false;
      if (getAudioSrc() === src) return false;
      audio.pause();
      if (sourceEl) sourceEl.setAttribute('src', src);
      audio.src = src;
      setPlaybackRate(preferredPlaybackRate, false);
      resetProgress(duration);
      return true;
    };
    const playAudio = () => {
      if (!audio) return;
      setPlayerError(null);
      if (!getAudioSrc()) {
        setControlsEnabled(false);
        setBtnState();
        return;
      }
      setControlsEnabled(true);
      let result;
      try {
        result = audio.play();
      } catch (_error) {
        setPlayerError(_error);
        setBtnState();
        return;
      }
      if (result && typeof result.catch === 'function') {
        result.then(() => {
          setPlayerError(null);
          setBtnState();
        }).catch((error) => {
          // Pausing or changing episode can cancel a pending play request.
          if (error.name !== 'AbortError') setPlayerError(error);
          setBtnState();
        });
      }
    };
    const setPlayerEpisode = (episode, options = {}) => {
      if (!(episode && typeof episode === 'object')) return;
      const src = episode.audio || episode.audioUrl || episode.audio_url || '';
      const title = episode.title || '';
      const pod = episode.pod || episode.podcast || '';
      const img = episode.image || '';
      const duration = episode.duration || '';
      const dateStr = episode.date || episode.published_at || '';
      const dateObj = dateStr ? new Date(dateStr) : null;

      if (src) {
        setAudioSource(src, duration);
        setControlsEnabled(true);
      }
      if (duration && !Number.isFinite(audio.duration)) setDurationText(duration);

      const titleEl = bar.querySelector('.title .ep-text');
      const podEl = bar.querySelector('.title .pod-name');
      if (titleEl && title) {
        titleEl.textContent = title;
        titleEl.removeAttribute('data-orig');
      }
      if (podEl && pod) podEl.textContent = pod;
      if (typeof updateMarquee === 'function') updateMarquee();
      const imgEl = bar.querySelector('.player-cover');
      if (imgEl && img && imgEl.getAttribute('src') !== img) imgEl.setAttribute('src', img);
      const meta = bar.querySelector('.meta');
      if (meta && !dateObj) meta.textContent = '';
      if (meta && dateObj && !Number.isNaN(dateObj.getTime())) {
        const d = `${dateObj.getFullYear()}-${String(dateObj.getMonth()+1).padStart(2,'0')}-${String(dateObj.getDate()).padStart(2,'0')}`;
        meta.textContent = d;
      }
      setMediaMeta(title, pod, img || currentCover());
      if (options.autoplay) playAudio();
      else setBtnState();
    };
    if (audio && !getAudioSrc()) {
      setControlsEnabled(false);
    }
    if (btn && audio) {
      btn.addEventListener('click', () => {
        if (audio.paused) playAudio(); else audio.pause();
      });
      audio.addEventListener('play', setBtnState);
      audio.addEventListener('pause', setBtnState);
      audio.addEventListener('ended', setBtnState);
      audio.addEventListener('error', setBtnState);
      setBtnState();
      applyMeta();
      audio.addEventListener('loadedmetadata', applyMeta);
      audio.addEventListener('play', applyMeta);
    }

    if (audio && progress && fill) {
      const update = () => {
        if (audio.duration && !isNaN(audio.duration)) {
          const pct = (audio.currentTime / audio.duration) * 100;
          fill.style.width = pct + '%';
          if (tCur) tCur.textContent = fmt(audio.currentTime);
          if (tDur) tDur.textContent = fmt(audio.duration);
          if (knob) knob.style.left = pct + '%';
        }
      };
      audio.addEventListener('timeupdate', update);
      audio.addEventListener('loadedmetadata', update);
      audio.addEventListener('durationchange', update);

      // Click + drag scrub
      let dragging = false;
      const seekTo = (clientX) => {
        const rect = progress.getBoundingClientRect();
        const x = Math.max(0, Math.min(rect.width, clientX - rect.left));
        const ratio = x / rect.width;
        if (audio.duration && !isNaN(audio.duration)) {
          audio.currentTime = ratio * audio.duration;
          update();
        }
      };
      progress.addEventListener('mousedown', (e) => { dragging = true; seekTo(e.clientX); });
      window.addEventListener('mousemove', (e) => { if (dragging) seekTo(e.clientX); });
      window.addEventListener('mouseup', () => { dragging = false; });
      progress.addEventListener('touchstart', (e) => { dragging = true; if (e.touches[0]) seekTo(e.touches[0].clientX); }, {passive:true});
      window.addEventListener('touchmove', (e) => { if (dragging && e.touches[0]) seekTo(e.touches[0].clientX); }, {passive:true});
      window.addEventListener('touchend', () => { dragging = false; });
      // Inline times in meta
      const tCurInline = bar.querySelector('.t-current-inline');
      const tDurInline = bar.querySelector('.t-duration-inline');
      const updateInline = () => {
        if (tCurInline) tCurInline.textContent = fmt(audio.currentTime);
        if (tDurInline && Number.isFinite(audio.duration)) tDurInline.textContent = fmt(audio.duration);
      };
      audio.addEventListener('timeupdate', updateInline);
      audio.addEventListener('loadedmetadata', updateInline);
      audio.addEventListener('durationchange', updateInline);
      updateInline();
    }

    // Seek controls: back/forward 15s
    if (audio) {
      const back = bar.querySelector('.seek-back');
      const fwd = bar.querySelector('.seek-forward');
      const seekBy = (delta) => {
        try {
          const dur = isFinite(audio.duration) ? audio.duration : null;
          let t = (audio.currentTime || 0) + delta;
          if (dur != null) t = Math.max(0, Math.min(dur, t));
          else t = Math.max(0, t);
          audio.currentTime = t;
        } catch {}
      };
      if (back) back.addEventListener('click', () => seekBy(-15));
      if (fwd) fwd.addEventListener('click', () => seekBy(15));
    }

    // Volume & mute controls
    if (audio && vol) {
      try { vol.value = String(audio.volume || 1); } catch {}
      const applyMuteState = () => {
        if (muteBtn) {
          if (audio.muted || (audio.volume === 0)) muteBtn.classList.add('is-muted');
          else muteBtn.classList.remove('is-muted');
        }
      };
      vol.addEventListener('input', () => {
        const v = parseFloat(vol.value);
        if (!Number.isNaN(v)) {
          audio.volume = Math.max(0, Math.min(1, v));
          if (audio.volume === 0) audio.muted = true; else if (audio.muted) audio.muted = false;
          applyMuteState();
        }
      });
      audio.addEventListener('volumechange', () => {
        if (typeof audio.volume === 'number' && !Number.isNaN(audio.volume)) {
          vol.value = String(audio.volume);
        }
        applyMuteState();
      });
    }
    if (audio && muteBtn) {
      muteBtn.addEventListener('click', () => {
        audio.muted = !audio.muted;
        if (audio.muted) {
          if (vol) vol.value = '0';
        } else {
          if (vol && parseFloat(vol.value) === 0) { vol.value = '0.5'; audio.volume = 0.5; }
        }
        muteBtn.classList.toggle('is-muted', audio.muted || (audio.volume === 0));
      });
      muteBtn.classList.toggle('is-muted', audio.muted || (audio.volume === 0));
    }

    // Playback speed popover
    if (audio) {
      const closePopover = () => {
        if (speedPopover) speedPopover.hidden = true;
        if (speedBtn) speedBtn.setAttribute('aria-expanded', 'false');
        speedWrap && speedWrap.classList.remove('open');
      };
      const openPopover = () => {
        if (speedPopover) speedPopover.hidden = false;
        if (speedBtn) speedBtn.setAttribute('aria-expanded', 'true');
        speedWrap && speedWrap.classList.add('open');
      };
      if (speedBtn && speedPopover) {
        speedBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          if (speedPopover.hidden) openPopover(); else closePopover();
        });
        window.addEventListener('click', (e) => {
          if (!speedWrap) return;
          if (speedWrap.contains(e.target)) return;
          closePopover();
        });
      }
      if (speedOpts && speedOpts.length) {
        speedOpts.forEach((opt) => {
          opt.addEventListener('click', (e) => {
            const rate = parseFloat(opt.getAttribute('data-rate') || '1');
            if (!Number.isNaN(rate)) {
              setPlaybackRate(rate, true);
            }
            closePopover();
          });
        });
      }
      window.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closePopover();
      });
      audio.addEventListener('loadedmetadata', () => setPlaybackRate(preferredPlaybackRate, false));
      audio.addEventListener('ratechange', () => {
        if (Number.isFinite(audio.playbackRate)) {
          preferredPlaybackRate = audio.playbackRate;
          updateSpeedUi(audio.playbackRate);
        }
      });
      setPlaybackRate(preferredPlaybackRate, false);
    }

    // Episode title marquee if overflowing & row play buttons
    const marquee = bar.querySelector('.ep-marquee');
    const epText = marquee ? marquee.querySelector('.ep-text') : null;
    const updateMarquee = () => {
      if (!(marquee && epText)) return;
      const orig = epText.getAttribute('data-orig') || epText.textContent || '';
      epText.setAttribute('data-orig', orig);
      // Reset to original before measuring
      epText.textContent = orig;
      const overflow = epText.scrollWidth > marquee.clientWidth + 8;
      const isMobile = window.innerWidth <= 720;
      if (overflow && isMobile) {
        marquee.classList.add('is-overflow');
        epText.textContent = `${orig}   •   ${orig}`;
      } else {
        marquee.classList.remove('is-overflow');
        epText.textContent = orig;
      }
    };
    updateMarquee();
    window.addEventListener('resize', updateMarquee);
    window.podrinPlayer = {
      hasAudio: () => Boolean(getAudioSrc()),
      setEpisode: setPlayerEpisode,
      play: playAudio,
      setRate: (rate) => setPlaybackRate(rate, true),
      pause: () => { if (audio) audio.pause(); },
    };

    // Keyboard shortcuts for player (desktop accessibility)
    window.addEventListener('keydown', (e) => {
      if (!audio || !getAudioSrc()) return;
      const active = document.activeElement;
      const isInput = active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.isContentEditable);
      if (isInput) return;
      if (document.body.classList.contains('search-open')) return;

      switch (e.key) {
        case ' ':
          if (active === btn) {
            e.preventDefault();
            if (audio.paused) playAudio(); else audio.pause();
          }
          break;
        case 'ArrowLeft':
          if (bar.contains(active) || active === document.body) {
            e.preventDefault();
            if (isFinite(audio.duration)) audio.currentTime = Math.max(0, audio.currentTime - 10);
          }
          break;
        case 'ArrowRight':
          if (bar.contains(active) || active === document.body) {
            e.preventDefault();
            if (isFinite(audio.duration)) audio.currentTime = Math.min(audio.duration, audio.currentTime + 10);
          }
          break;
        case 'm':
        case 'M':
          if (!isInput) {
            audio.muted = !audio.muted;
            if (muteBtn) muteBtn.classList.toggle('is-muted', audio.muted);
          }
          break;
      }
    });

    // Save progress to localStorage for "continue listening"
    const saveProgress = () => {
      if (!audio || !getAudioSrc() || !isFinite(audio.currentTime) || audio.currentTime < 5) return;
      try {
        const src = getAudioSrc();
        const data = { src, time: audio.currentTime, ts: Date.now() };
        localStorage.setItem('podrin-last-progress', JSON.stringify(data));
      } catch {}
    };
    if (audio) {
      audio.addEventListener('timeupdate', () => {
        if (Math.floor(audio.currentTime) % 10 === 0) saveProgress();
      });
      audio.addEventListener('pause', saveProgress);
      window.addEventListener('beforeunload', saveProgress);
    }

    // Per-row play button: swap top player to target episode
    bar.ownerDocument.addEventListener('click', (e) => {
      const rowBtn = e.target.closest('.row-play') ||
        e.target.closest('[data-play-title]')?.closest('li')?.querySelector('.row-play');
      if (!rowBtn || !audio) return;
      if (rowBtn.dataset.audio === getAudioSrc() && !audio.paused) {
        audio.pause();
        return;
      }
      setPlayerEpisode({
        audio: rowBtn.getAttribute('data-audio') || '',
        title: rowBtn.getAttribute('data-title') || '',
        pod: rowBtn.getAttribute('data-pod') || '',
        image: rowBtn.getAttribute('data-image') || '',
        duration: rowBtn.getAttribute('data-duration') || '',
        date: rowBtn.getAttribute('data-date') || '',
      }, { autoplay: true });
      updateMarquee();
    });
  }
  // (Charts) No progressive reveal; Top 100 uses 2-column layout

  // Search overlay
  const searchToggles = document.querySelectorAll('.search-toggle');
  const searchOverlay = document.getElementById('search-overlay');
  const searchInput = document.getElementById('search-input');
  const searchResults = document.getElementById('search-results');
  // A bounded demo can embed its own index, including project-relative URLs.
  const embeddedIndex = document.getElementById('podrin-index');
  let searchData = embeddedIndex ? JSON.parse(embeddedIndex.textContent) : null;
  const setTogglesUI = (open) => {
    searchToggles.forEach((t) => {
      try { t.setAttribute('aria-expanded', open ? 'true' : 'false'); } catch {}
      t.classList.toggle('is-open', open);
    });
  };
  const openSearch = async () => {
    if (!searchOverlay) return;
    searchOverlay.inert = false;
    searchOverlay.setAttribute('aria-hidden', 'false');
    searchOverlay.classList.add('open');
    document.body.classList.add('search-open'); // prevent background scroll
    setTogglesUI(true);
    setHeaderH();
    // Lazy load index
    if (!searchData) {
      try {
        const res = await fetch((document.querySelector('base')?.href || '/') + 'search-index.json', { cache: 'no-store' });
        const data = await res.json();
        searchData = Array.isArray(data.podcasts) ? data.podcasts : [];
      } catch (e) { searchData = []; }
    }
    setTimeout(() => { if (searchInput) searchInput.focus(); }, 10);
  };
  const closeSearch = () => {
    if (!searchOverlay?.classList.contains('open')) return;
    searchOverlay.inert = true;
    searchOverlay.setAttribute('aria-hidden', 'true');
    searchOverlay.classList.remove('open');
    document.body.classList.remove('search-open');
    document.body.classList.remove('menu-open'); // safety: ensure scroll enabled
    setTogglesUI(false);
    const toggle = window.innerWidth <= 885 ? document.getElementById('nav-toggle') : document.getElementById('search-toggle');
    toggle?.focus();
    if (searchInput) searchInput.value = '';
    if (searchResults) searchResults.innerHTML = '';
  };
  if (searchToggles.length && searchOverlay) {
    const handleToggle = (e) => {
      e.preventDefault();
      const willOpen = !searchOverlay.classList.contains('open');
      if (willOpen) {
        // If mobile menu is open, close it first
        const mobileMenu = document.getElementById('mobile-menu');
        const mobileOverlay = document.getElementById('mobile-overlay');
        const navToggle = document.getElementById('nav-toggle');
        if (mobileMenu && mobileMenu.classList.contains('open')) {
          mobileMenu.inert = true;
          mobileMenu.classList.remove('open');
          if (mobileOverlay) mobileOverlay.classList.remove('open');
          document.body.classList.remove('menu-open');
          try { if (navToggle) navToggle.setAttribute('aria-expanded','false'); } catch {}
        }
        openSearch();
      } else {
        closeSearch();
      }
    };
    searchToggles.forEach((t) => t.addEventListener('click', handleToggle));
    window.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeSearch(); });
  }
  if (searchOverlay) {
    searchOverlay.addEventListener('click', (e) => {
      const inner = searchOverlay.querySelector('.search-inner');
      if (!inner) return;
      if (!inner.contains(e.target)) closeSearch();
    });
  }
  const renderResults = (items) => {
    if (!searchResults) return;
    searchResults.innerHTML = '';
    const frag = document.createDocumentFragment();
    items.slice(0, 30).forEach((p) => {
      const a = document.createElement('a');
      a.className = 'search-item';
      const slug = p.slug || 'pod';
      a.href = embeddedIndex ? p.url : `/pod/${p.id}/${slug}/`;
      const img = document.createElement('img');
      img.className = 'cover';
      img.src = p.artworkUrl100 || p.artworkUrl || '';
      img.alt = '';
      img.width = img.height = 50;
      const wrap = document.createElement('div');
      const t = document.createElement('div'); t.className = 'title'; t.textContent = p.name || '';
      const ar = document.createElement('div'); ar.className = 'artist'; ar.textContent = p.artistName || '';
      wrap.appendChild(t); wrap.appendChild(ar);
      a.appendChild(img); a.appendChild(wrap);
      const item = document.createElement('li');
      item.appendChild(a);
      frag.appendChild(item);
    });
    if (!items.length && embeddedIndex) {
      const empty = document.createElement('li');
      empty.className = 'empty-state';
      empty.textContent = 'Ingen podd eller utgivare matchar sökningen.';
      frag.appendChild(empty);
    }
    searchResults.appendChild(frag);
  };
  if (searchInput) {
    searchInput.addEventListener('input', () => {
      const norm = (value) => String(value || '').toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
      const q = norm(searchInput.value.trim());
      if (!q) { if (searchResults) searchResults.innerHTML = ''; return; }
      if (!searchData) return;
      const items = searchData.filter((p) => norm(p.name).includes(q) || norm(p.artistName).includes(q));
      renderResults(items);
    });
  }
  // Mobile nav toggle
  const navToggle = document.getElementById('nav-toggle');
  const mobileMenu = document.getElementById('mobile-menu');
  const mobileOverlay = document.getElementById('mobile-overlay');
  const mobileClose = document.querySelector('.mobile-close');
  if (navToggle && mobileMenu) {
    const closeMenu = () => {
      if (!mobileMenu.classList.contains('open')) return;
      mobileMenu.inert = true;
      mobileMenu.classList.remove('open');
      if (mobileOverlay) mobileOverlay.classList.remove('open');
      document.body.classList.remove('menu-open');
      try { navToggle.setAttribute('aria-expanded', 'false'); } catch {}
      // Restore focus to toggle for accessibility
      try { navToggle.focus(); } catch {}
    };
    const openMenu = () => {
      mobileMenu.inert = false;
      mobileMenu.classList.add('open');
      if (mobileOverlay) mobileOverlay.classList.add('open');
      document.body.classList.add('menu-open');
      try { navToggle.setAttribute('aria-expanded', 'true'); } catch {}
      // Focus the first link in the menu
      const firstLink = mobileMenu.querySelector('a');
      if (firstLink) firstLink.focus();
    };
    navToggle.addEventListener('click', () => {
      if (searchOverlay && searchOverlay.classList.contains('open')) return; // disable menu when search is open
      if (mobileMenu.classList.contains('open')) closeMenu(); else openMenu();
    });
    if (mobileOverlay) mobileOverlay.addEventListener('click', closeMenu);
    if (mobileClose) mobileClose.addEventListener('click', closeMenu);
    mobileMenu.addEventListener('click', (e) => {
      const a = e.target.closest('a');
      if (a) closeMenu();
    });
    // ESC closes
    window.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeMenu(); });
    // Focus trap inside menu when open
    const trap = (e) => {
      if (!mobileMenu.classList.contains('open')) return;
      if (e.key !== 'Tab') return;
      const focusables = mobileMenu.querySelectorAll('a, button');
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey) {
        if (document.activeElement === first) { e.preventDefault(); last.focus(); }
      } else {
        if (document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    window.addEventListener('keydown', trap);
    // Swipe-right to close
    let startX = null, startY = null;
    mobileMenu.addEventListener('touchstart', (e) => { const t = e.touches[0]; if (!t) return; startX = t.clientX; startY = t.clientY; }, {passive:true});
    mobileMenu.addEventListener('touchend', () => { startX = null; startY = null; });
    mobileMenu.addEventListener('touchmove', (e) => {
      if (startX == null) return;
      const t = e.touches[0]; if (!t) return;
      const dx = t.clientX - startX; const dy = t.clientY - startY;
      if (Math.abs(dx) > 30 && Math.abs(dx) > Math.abs(dy)) { closeMenu(); startX = null; startY = null; }
    }, {passive:true});
  }

  // (Charts quick jump removed)

  // Defer rendering for genre overview mini-covers
  try {
    const nodes = document.querySelectorAll('.defer-covers[data-srcs]');
    if (nodes && 'IntersectionObserver' in window) {
      const io = new IntersectionObserver((entries, obs) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const parent = entry.target;
          const el = parent.querySelector('.defer-covers[data-srcs]');
          if (!el) { obs.unobserve(parent); return; }
          const raw = el.getAttribute('data-srcs') || '';
          let dec = raw;
          try { dec = decodeURIComponent(raw); } catch {}
          const srcs = dec.split('|').filter(Boolean);
          if (srcs.length) {
            const frag = document.createDocumentFragment();
            srcs.forEach((u) => {
              const img = document.createElement('img');
              img.setAttribute('loading', 'lazy');
              img.setAttribute('decoding', 'async');
              img.setAttribute('width', '60');
              img.setAttribute('height', '60');
              img.alt = '';
              img.src = u;
              frag.appendChild(img);
            });
            el.appendChild(frag);
            el.removeAttribute('data-srcs');
          }
          obs.unobserve(parent);
        });
      }, { rootMargin: '250px 0px' });
      nodes.forEach((d) => {
        const parent = d.closest('.cover-item') || d;
        io.observe(parent);
      });
    }
  } catch {}

  // ─── Toast Notification System ───
  window.podrinToast = (message, type = 'info', duration = 3000) => {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.classList.add('toast-out');
      setTimeout(() => el.remove(), 300);
    }, duration);
  };

  // ─── Full Player Logic ───
  const fullPlayer = document.getElementById('full-player');
  const fpClose = fullPlayer && fullPlayer.querySelector('.full-player-close');
  const fpCover = document.getElementById('fp-cover');
  const fpTitle = document.getElementById('fp-title');
  const fpPod = document.getElementById('fp-pod');
  const fpFill = document.getElementById('fp-fill');
  const fpCur = document.getElementById('fp-cur');
  const fpDur = document.getElementById('fp-dur');
  const fpBar = document.getElementById('fp-bar');
  const fpPlay = document.getElementById('fp-play');
  const fpBack = document.getElementById('fp-back');
  const fpFwd = document.getElementById('fp-fwd');
  const fpSpeed = document.getElementById('fp-speed');
  const fpSpeedLabel = document.getElementById('fp-speed-label');
  const openFpBtn = document.getElementById('open-full-player');

  const openFullPlayer = () => {
    if (!fullPlayer) return;
    fullPlayer.inert = false;
    fullPlayer.classList.add('open');
    fullPlayer.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    syncFullPlayer();
    fpClose?.focus({ preventScroll: true });
  };
  const closeFullPlayer = () => {
    if (!fullPlayer) return;
    openFpBtn?.focus({ preventScroll: true });
    fullPlayer.inert = true;
    fullPlayer.classList.remove('open');
    fullPlayer.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
  };

  const syncFullPlayer = () => {
    if (!fullPlayer || !bar) return;
    const audio = bar.querySelector('audio');
    const coverEl = bar.querySelector('.player-cover');
    const podEl = bar.querySelector('.pod-name');
    const epEl = bar.querySelector('.ep-text');
    if (fpCover && coverEl) fpCover.src = coverEl.src || '';
    if (fpTitle && epEl) fpTitle.textContent = epEl.dataset.orig || epEl.textContent || '';
    if (fpCur) fpCur.textContent = bar.querySelector('.t-current-inline')?.textContent || '0:00';
    if (fpDur) fpDur.textContent = bar.querySelector('.t-duration-inline')?.textContent || '0:00';
    if (fpFill) fpFill.style.width = bar.querySelector('.progress-fill')?.style.width || '0%';
    if (fpPod && podEl) fpPod.textContent = podEl.textContent || '';
    if (fpPlay && audio) fpPlay.classList.toggle('is-playing', !audio.paused && !audio.ended);
    if (fpSpeedLabel && audio) fpSpeedLabel.textContent = `${String(audio.playbackRate).replace(/\.0$/, '')}x`;
  };

  if (openFpBtn) openFpBtn.addEventListener('click', openFullPlayer);
  if (fpClose) fpClose.addEventListener('click', closeFullPlayer);
  if (fullPlayer) {
    window.addEventListener('keydown', (e) => {
      if (!fullPlayer.classList.contains('open')) return;
      if (e.key === 'Escape') closeFullPlayer();
      if (e.key === 'Tab' && e.shiftKey && document.activeElement === fpClose) {
        e.preventDefault();
        fpSpeed?.focus();
      } else if (e.key === 'Tab' && !e.shiftKey && document.activeElement === fpSpeed) {
        e.preventDefault();
        fpClose?.focus();
      }
    });
  }

  if (fpPlay && bar) {
    fpPlay.addEventListener('click', () => {
      const audio = bar.querySelector('audio');
      if (!audio) return;
      if (audio.paused) window.podrinPlayer.play();
      else audio.pause();
    });
  }
  if (fpBack && bar) {
    fpBack.addEventListener('click', () => {
      const audio = bar.querySelector('audio');
      if (audio && isFinite(audio.duration)) audio.currentTime = Math.max(0, audio.currentTime - 15);
    });
  }
  if (fpFwd && bar) {
    fpFwd.addEventListener('click', () => {
      const audio = bar.querySelector('audio');
      if (audio && isFinite(audio.duration)) audio.currentTime = Math.min(audio.duration, audio.currentTime + 15);
    });
  }
  if (fpSpeed && bar) {
    const speeds = [0.75, 1, 1.25, 1.5, 2];
    fpSpeed.addEventListener('click', () => {
      const audio = bar.querySelector('audio');
      if (!audio) return;
      const cur = audio.playbackRate;
      const idx = speeds.findIndex((s) => Math.abs(s - cur) < 0.01);
      const next = speeds[(idx + 1) % speeds.length];
      window.podrinPlayer.setRate(next);
      if (fpSpeedLabel) fpSpeedLabel.textContent = `${next}x`;
    });
  }

  // Sync full player progress
  if (bar && fullPlayer) {
    const audio = bar.querySelector('audio');
    if (audio) {
      const fmtTime = (sec) => {
        if (!isFinite(sec)) return '0:00';
        const s = Math.floor(sec % 60).toString().padStart(2, '0');
        const m = Math.floor((sec / 60) % 60).toString();
        const h = Math.floor(sec / 3600);
        return h > 0 ? `${h}:${m.padStart(2, '0')}:${s}` : `${m}:${s}`;
      };
      const updateFp = () => {
        if (!fullPlayer.classList.contains('open')) return;
        if (audio.duration && !isNaN(audio.duration)) {
          const pct = (audio.currentTime / audio.duration) * 100;
          if (fpFill) fpFill.style.width = pct + '%';
          if (fpCur) fpCur.textContent = fmtTime(audio.currentTime);
          if (fpDur) fpDur.textContent = fmtTime(audio.duration);
        }
        fpPlay && fpPlay.classList.toggle('is-playing', !audio.paused && !audio.ended);
      };
      audio.addEventListener('timeupdate', updateFp);
      audio.addEventListener('loadedmetadata', updateFp);
      audio.addEventListener('play', updateFp);
      audio.addEventListener('pause', updateFp);

      // Full player scrub
      if (fpBar) {
        const seekFp = (clientX) => {
          const rect = fpBar.getBoundingClientRect();
          const x = Math.max(0, Math.min(rect.width, clientX - rect.left));
          const ratio = x / rect.width;
          if (audio.duration && !isNaN(audio.duration)) {
            audio.currentTime = ratio * audio.duration;
            updateFp();
          }
        };
        let fpDrag = false;
        fpBar.addEventListener('mousedown', (e) => { fpDrag = true; seekFp(e.clientX); });
        window.addEventListener('mousemove', (e) => { if (fpDrag) seekFp(e.clientX); });
        window.addEventListener('mouseup', () => { fpDrag = false; });
        fpBar.addEventListener('touchstart', (e) => { fpDrag = true; if (e.touches[0]) seekFp(e.touches[0].clientX); }, { passive: true });
        window.addEventListener('touchmove', (e) => { if (fpDrag && e.touches[0]) seekFp(e.touches[0].clientX); }, { passive: true });
        window.addEventListener('touchend', () => { fpDrag = false; });
      }
    }
  }

  // ─── Error Retry Button ───
  if (bar) {
    const retryBtn = bar.querySelector('.player-error-retry');
    if (retryBtn) {
      retryBtn.addEventListener('click', () => {
        const audio = bar.querySelector('audio');
        if (!audio) return;
        bar.removeAttribute('data-player-error');
        audio.load();
        window.podrinPlayer.play();
      });
    }
    const audio = bar.querySelector('audio');
    if (audio) {
      audio.addEventListener('error', () => {
        const err = audio.error;
        const msg = err ? (err.message || 'Uppspelningsfel') : 'Uppspelningsfel';
        bar.setAttribute('data-player-error', msg);
      });
      audio.addEventListener('play', () => bar.removeAttribute('data-player-error'));
    }
  }

  // ─── Active Episode Highlighting ───
  if (bar) {
    const audio = bar.querySelector('audio');
    const highlightActive = () => {
      const src = audio?.currentSrc || audio?.src || '';
      document.querySelectorAll('.episodes li .row-play').forEach((btn) => {
        const playing = Boolean(src && !audio.paused && !audio.ended && btn.dataset.audio === src);
        btn.closest('li')?.classList.toggle('is-playing', playing);
        btn.classList.toggle('is-playing', playing);
        btn.setAttribute('aria-pressed', String(playing));
        if (btn.closest('[data-episode]')) {
          btn.setAttribute('aria-label', (playing ? 'Pausa ' : 'Spela ') + btn.dataset.title);
        }
      });
    };
    if (audio) {
      audio.addEventListener('play', highlightActive);
      audio.addEventListener('pause', highlightActive);
      audio.addEventListener('loadedmetadata', highlightActive);
    }
    document.addEventListener('click', (e) => {
      if (e.target.closest && e.target.closest('.row-play')) {
        setTimeout(highlightActive, 50);
      }
    });
  }
});
