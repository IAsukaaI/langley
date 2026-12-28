(() => {
  const WS_URL = "ws://127.0.0.1:8765";
  const HOST = location.hostname;

  let ws = null;
  let reconnectTimer = null;
  let lastTrackSig = "";
  let lastPlaying = null;

  function parseTimeStr(s) {
    if (!s) return 0;
    const parts = s.trim().split(":").map((p) => parseInt(p, 10));
    if (parts.some((n) => Number.isNaN(n))) return 0;
    if (parts.length === 2) return (parts[0] * 60 + parts[1]) * 1000;
    if (parts.length === 3) return (parts[0] * 3600 + parts[1] * 60 + parts[2]) * 1000;
    return 0;
  }

  function mediaSessionArt() {
    const ms = navigator.mediaSession && navigator.mediaSession.metadata;
    if (!ms || !ms.artwork || !ms.artwork.length) return "";
    const sorted = [...ms.artwork].sort((a, b) => {
      const aw = parseInt((a.sizes || "0").split("x")[0], 10) || 0;
      const bw = parseInt((b.sizes || "0").split("x")[0], 10) || 0;
      return bw - aw;
    });
    return sorted[0].src || "";
  }

  function readSpotifyWeb() {
    const ms = navigator.mediaSession && navigator.mediaSession.metadata;
    const titleEl = document.querySelector('[data-testid="context-item-link"]');
    const artistEls = document.querySelectorAll('[data-testid="context-item-info-artist"]');
    const title = (titleEl && titleEl.textContent.trim()) || (ms && ms.title) || "";
    if (!title) return null;

    const artist =
      Array.from(artistEls)
        .map((el) => el.textContent.trim())
        .filter(Boolean)
        .join(", ") ||
      (ms && ms.artist) ||
      "";
    const album = (ms && ms.album) || "";
    const coverEl = document.querySelector('[data-testid="cover-art-image"]');
    const art = (coverEl && coverEl.src) || mediaSessionArt();

    const posEl = document.querySelector('[data-testid="playback-position"]');
    const durEl = document.querySelector('[data-testid="playback-duration"]');
    const posMs = parseTimeStr(posEl ? posEl.textContent : "");
    const durMs = parseTimeStr(durEl ? durEl.textContent : "");

    const playBtn = document.querySelector('[data-testid="control-button-playpause"]');
    const aria = (playBtn && (playBtn.getAttribute("aria-label") || "")).toLowerCase();
    const isPlaying = aria.includes("pause") || (navigator.mediaSession && navigator.mediaSession.playbackState === "playing");

    let trackUrl = "";
    let trackUri = "";
    const linkEl =
      (titleEl && titleEl.href && titleEl.href.includes("/track/") ? titleEl : null) ||
      document.querySelector('[data-testid="now-playing-widget"] a[href*="/track/"]');
    if (linkEl && linkEl.href && linkEl.href.includes("/track/")) {
      trackUrl = linkEl.href;
      const m = trackUrl.match(/\/track\/([A-Za-z0-9]+)/);
      if (m) trackUri = `spotify:track:${m[1]}`;
    }
    if (!trackUri) {
      trackUri = `browser:spotify:${artist.toLowerCase()}::${title.toLowerCase()}`;
    }

    return {
      sourceLabel: "Browser · Spotify",
      sourceKind: "spotify",
      uri: trackUri,
      trackUrl,
      title,
      artist,
      album,
      art,
      posMs,
      durMs,
      isPlaying: Boolean(isPlaying),
    };
  }

  function readYouTubeMusic() {
    const video = document.querySelector("video");
    const ms = navigator.mediaSession && navigator.mediaSession.metadata;
    const titleEl = document.querySelector("ytmusic-player-bar .title");
    const title = (titleEl && titleEl.textContent.trim()) || (ms && ms.title) || "";
    if (!title) return null;

    const byline = document.querySelector("ytmusic-player-bar .byline");
    let artist = (ms && ms.artist) || "";
    let album = (ms && ms.album) || "";
    if (!artist && byline) {
      const parts = byline.textContent.split("•").map((s) => s.trim());
      artist = parts[0] || "";
      if (parts.length > 1) album = parts[1];
    }

    const imgEl = document.querySelector("ytmusic-player-bar img.image");
    const art = mediaSessionArt() || (imgEl && imgEl.src) || "";

    const urlParams = new URLSearchParams(location.search);
    const vid = urlParams.get("v") || "";
    const uri = vid ? `ytmusic:track:${vid}` : `browser:ytmusic:${artist.toLowerCase()}::${title.toLowerCase()}`;
    const trackUrl = vid ? `https://music.youtube.com/watch?v=${vid}` : location.href;

    const posMs = video && Number.isFinite(video.currentTime) ? Math.floor(video.currentTime * 1000) : 0;
    const durMs = video && Number.isFinite(video.duration) ? Math.floor(video.duration * 1000) : 0;
    const isPlaying = video ? !video.paused && !video.ended : false;

    return {
      sourceLabel: "Browser · YouTube Music",
      sourceKind: "ytmusic",
      uri,
      trackUrl,
      title,
      artist,
      album,
      art,
      posMs,
      durMs,
      isPlaying,
    };
  }

  function readYouTube() {
    const video = document.querySelector("video");
    if (!video || !location.pathname.startsWith("/watch")) return null;
    const ms = navigator.mediaSession && navigator.mediaSession.metadata;
    const h1 = document.querySelector("h1.ytd-watch-metadata yt-formatted-string");
    const title = (ms && ms.title) || (h1 && h1.textContent.trim()) || "";
    if (!title) return null;
    let artist = (ms && ms.artist) || "";
    if (artist.toLowerCase().endsWith(" - topic")) {
      artist = artist.slice(0, -8).trim();
    }
    const vid = new URLSearchParams(location.search).get("v") || "";
    return {
      sourceLabel: "Browser · YouTube",
      sourceKind: "ytmusic",
      uri: vid ? `ytmusic:track:${vid}` : `browser:youtube:${title.toLowerCase()}`,
      trackUrl: vid ? `https://www.youtube.com/watch?v=${vid}` : location.href,
      title,
      artist,
      album: "",
      art: mediaSessionArt() || (vid ? `https://i.ytimg.com/vi/${vid}/hqdefault.jpg` : ""),
      posMs: Number.isFinite(video.currentTime) ? Math.floor(video.currentTime * 1000) : 0,
      durMs: Number.isFinite(video.duration) ? Math.floor(video.duration * 1000) : 0,
      isPlaying: !video.paused && !video.ended,
    };
  }

  function readSoundCloud() {
    const ms = navigator.mediaSession && navigator.mediaSession.metadata;
    const titleEl = document.querySelector(".playbackSoundBadge__titleLink");
    const artistEl = document.querySelector(".playbackSoundBadge__lightLink");
    const title = (titleEl && titleEl.getAttribute("title")) || (ms && ms.title) || "";
    if (!title) return null;
    const artist = (artistEl && artistEl.textContent.trim()) || (ms && ms.artist) || "";
    const posEl = document.querySelector(".playbackTimeline__timePassed span:last-child");
    const durEl = document.querySelector(".playbackTimeline__duration span:last-child");
    const playBtn = document.querySelector(".playControl");
    const isPlaying = playBtn ? playBtn.classList.contains("playing") : false;
    const trackUrl = titleEl && titleEl.href ? titleEl.href : location.href;
    return {
      sourceLabel: "Browser · SoundCloud",
      sourceKind: "browser",
      uri: `browser:soundcloud:${artist.toLowerCase()}::${title.toLowerCase()}`,
      trackUrl,
      title,
      artist,
      album: "",
      art: mediaSessionArt(),
      posMs: parseTimeStr(posEl ? posEl.textContent : ""),
      durMs: parseTimeStr(durEl ? durEl.textContent : ""),
      isPlaying,
    };
  }

  function readState() {
    if (HOST.includes("open.spotify.com")) return readSpotifyWeb();
    if (HOST.includes("music.youtube.com")) return readYouTubeMusic();
    if (HOST.includes("youtube.com")) return readYouTube();
    if (HOST.includes("soundcloud.com")) return readSoundCloud();
    return null;
  }

  function handleCommand(cmd) {
    if (!cmd || typeof cmd !== "object") return;
    if (cmd.type === "request_state") {
      lastTrackSig = "";
      pushState();
      return;
    }
    const video = document.querySelector("video");
    if (cmd.type === "seek" && video && typeof cmd.position_ms === "number") {
      video.currentTime = Math.max(0, cmd.position_ms / 1000);
      return;
    }
    if (cmd.type === "player") {
      const a = cmd.action;
      if (HOST.includes("open.spotify.com")) {
        const map = {
          toggle: '[data-testid="control-button-playpause"]',
          play: '[data-testid="control-button-playpause"]',
          pause: '[data-testid="control-button-playpause"]',
          next: '[data-testid="control-button-skip-forward"]',
          prev: '[data-testid="control-button-skip-back"]',
        };
        const btn = document.querySelector(map[a]);
        if (btn) btn.click();
      } else if (HOST.includes("music.youtube.com")) {
        const map = {
          toggle: "#play-pause-button",
          play: "#play-pause-button",
          pause: "#play-pause-button",
          next: ".next-button",
          prev: ".previous-button",
        };
        const btn = document.querySelector(map[a]);
        if (btn) btn.click();
      } else if (video) {
        if (a === "toggle") (video.paused ? video.play() : video.pause());
        else if (a === "play") video.play();
        else if (a === "pause") video.pause();
      }
    }
  }

  function sendJson(obj) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ client: "browser", ...obj }));
    }
  }

  function pushState() {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const st = readState();
    if (!st) return;

    const sig = `${st.uri}|${st.title}|${st.artist}|${st.art}`;
    if (sig !== lastTrackSig) {
      lastTrackSig = sig;
      sendJson({
        type: "track_change",
        track_uri: st.uri,
        track_url: st.trackUrl,
        page_url: location.href,
        title: st.title,
        artist: st.artist,
        album: st.album,
        album_art: st.art,
        duration_ms: st.durMs,
        source_kind: st.sourceKind,
        source_label: st.sourceLabel,
        is_playing: st.isPlaying,
      });
    }
    if (st.isPlaying || lastPlaying !== st.isPlaying) {
      lastPlaying = st.isPlaying;
      sendJson({
        type: "position",
        position_ms: st.posMs,
        duration_ms: st.durMs,
        is_playing: st.isPlaying,
      });
    }
  }

  function connect() {
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
    try {
      ws = new WebSocket(WS_URL);
      ws.onopen = () => {
        lastTrackSig = "";
        sendJson({ type: "hello", host: HOST });
        pushState();
      };
      ws.onmessage = (ev) => {
        try {
          handleCommand(JSON.parse(ev.data));
        } catch (_) {}
      };
      ws.onclose = () => {
        ws = null;
        scheduleReconnect();
      };
      ws.onerror = () => {
        try {
          ws.close();
        } catch (_) {}
      };
    } catch (_) {
      scheduleReconnect();
    }
  }

  function scheduleReconnect() {
    if (reconnectTimer) return;
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      connect();
    }, 3000);
  }

  connect();
  setInterval(pushState, 500);
})();
