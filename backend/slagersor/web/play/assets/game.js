/* SlágerSor party game — vanilla JS, mobile first, no build step */
(() => {
  'use strict';

  const I18N = {
    en: {
      editor: 'Collection console',
      consoleLink: 'Collection console',
      setupLead: 'One phone, everybody around it.',
      stepOf: 'Step {n} of {total}',
      step1Title: 'Sources',
      step1Lead: 'Pick the catalogs to play from. More sources can come here later.',
      scopeHuHint: 'Hungarian scene',
      scopeIntlHint: 'everything else',
      statusTitle: 'Which songs? (verification)',
      statusVerified: 'Confirmed year',
      statusVerifiedHint: 'verified / corroborated',
      statusDisputed: 'Disputed',
      statusDisputedHint: 'sources disagree, the year is uncertain',
      songDetails: 'Song details',
      checkSong: 'How sure is this year?',
      checkLoading: 'Loading the evidence…',
      checkNoEvidence: 'No stored evidence rows for this song.',
      checkAlternatives: 'Identification candidates (never used for the year)',
      checkFailed: 'Could not load the evidence: {error}',
      statusVerifiedShort: 'verified (MusicBrainz)',
      statusCorroboratedShort: 'corroborated (MusicBrainz + second source)',
      statusDisputedShort: 'disputed — sources disagree',
      statusUnverifiedShort: 'unverified — the year is only a hint',
      statusRejectedShort: 'rejected',

      correctAnswer: 'Correct answer',
      answerNewer: 'The song IS newer than the shown year.',
      answerOlder: 'The song is older than the shown year.',
      answerEqual: 'Same year as shown (counts as wrong in this variant).',
      placements: 'Chart placements',
      startAnchorHint2:
        "The starting song is shown with its year and starts the chain; it scores nothing. After every song the reference moves to the revealed song's year.",
      chainHowItWorks:
        "Each round shows the previous song's year; guess newer or older. After the guess the song, its exact date and its chart placements are shown.",
      dealYear: 'The app picks a year, then a random song from it',
      step2Title: 'Variant',
      step2Lead: 'Choose how you play.',
      step3Title: 'Settings',
      step3SubChain: 'SlágerLánc: where the chain starts and what the next reference is.',
      step3SubSort: 'SlágerSor: what is random when the songs are dealt.',
      next: 'Next',
      nextStep: 'Next',
      back: 'Back',
      start: 'Start game',
      moreSettings: 'More settings',
      extrasTitle: 'Extras',

      // sources / databases
      databases: 'Databases',
      databasesHint:
        'Every catalog found on the server. Put a catalog in the game; songs from the checked catalogs are merged without duplicates.',
      dbToggleHint: 'Put this catalog in the game',
      dbMissing: 'database file not found',
      dbNoYears: 'no songs yet',
      dbTop: 'Placements',
      dbNoCharts: 'No chart placements in this catalog',
      dbNoRanked:
        'This catalog has no year-end ranks (order-only lists); every playable song is used',
      dbSongs: '{n} songs',
      dbPlayable: '{n} playable',
      dbStreamable: '{n} with preview',
      dbYears: 'years {from}–{to}',
      dbNoStream: 'No song with a preview in this range — add YouTube clips in the console',
      dbContributes: '{n} songs in the game',
      chartTop: 'Top',
      chartYearFrom: 'From year',
      chartYearTo: 'To year',
      chartAny: 'Any',
      scopes: 'Music scene',
      scopeHu: 'Hungarian',
      scopeIntl: 'International',

      // variants
      variantTitle: 'Game variant',
      variantHint: 'Choose how you play.',
      variantChainTitle: 'SlágerLánc',
      variantChainDesc:
        'A timeline chain: each round shows a reference year/date and you guess whether the secret song is newer or older. The reference moves forward after every round.',
      variantSortTitle: 'SlágerSor',
      variantSortDesc:
        'One phone + paper, nothing to answer: the app plays a song, everybody places it on their own sorted list, then it is revealed.',

      // chain settings
      startAnchorTitle: 'Where does it start?',
      startAnchorHint:
        'The starting song (or year) anchors the first round; it is shown with its year and scores nothing.',
      seedRandom: 'Random',
      seedYear: 'From a year',
      seedYearLabel: 'Starting year',

      // sort settings
      dealModeTitle: 'What is random?',
      dealModeHint:
        'The app only plays and reveals the songs; everybody sorts them on paper. One song per round, never twice in the same game.',
      dealRandom: 'The song is fully random',
      dealYear: 'First a year, then a random song from it',
      revealYears: 'Reveal the year after each song (so the group can sort it)',
      roundsTitle: 'Rounds',

      // pool
      pool: '{n} playable songs match · years {from}–{to}',
      poolEmpty: 'No playable songs match these filters. Widen the years or the placements.',
      poolError: 'Could not build the game: {error}',
      loadError: 'Could not load the game data: {error}',
      startError: 'Could not start the game: {error}',
      unreachable: 'Could not load the song. Check the connection and tap play again.',
      chooseDb: 'Put at least one database in the game.',
      chooseScope: 'Choose at least one music scene.',
      chooseStatus: 'Choose at least one song type.',
      chartError: 'The year range is invalid for one of the databases.',
      yearError: 'The "From" year must not be after the "To" year.',

      // play – chain
      seedTag: 'Starting song',
      you: 'You',
      computer: 'Computer',
      roundOf: 'Round {n} / {total}',
      listen: 'Listen',
      listenHint: 'Tap play, then guess: is this song newer or older?',
      playAgain: 'Play again',
      playing: 'Playing…',
      paused: 'Paused',
      ended: 'Clip finished',
      audioError: 'Playback failed — tap play to try again.',
      compareTo: 'Compare to {date}',
      newer: 'Newer',
      older: 'Older',
      thanDate: 'than this date',
      thanYear: 'than this year',
      refineAnchor: 'I know the exact release date',
      refineAnchorHint:
        'Adjust the year/month/day if you remember the real date; the “newer/older” answer is checked against it.',
      anchorYear: 'Year',
      anchorMonth: 'Month',
      anchorDay: 'Day',
      challengeHint: 'This song has a known release date. In which year was it released?',
      guessYear: 'Reveal year',
      yearRequired: 'Enter a year (1850–2100).',
      guessError: 'The guess could not be checked: {error}',
      correct: 'Correct!',
      wrong: 'Wrong',
      revealed: 'Revealed',
      nextRound: 'Next song',
      seeResults: 'See results',
      endGame: 'End game',
      revealGiveUp: 'Reveal without guessing',

      // play – sort
      sortIntro:
        'Listen, place the song on your own list, then continue. The app tells you what it was so everybody can place it.',
      sortPlaceHint: 'Write the song and year onto your paper list in sorted order.',
      sortContinue: 'Reveal and continue',
      sortLast: 'Reveal and finish',
      sortStart: 'Deal the first song',
      sortNext: 'Next song',
      sortDoneText: '{n} songs, sorted on paper. Compare your papers!',
      roundCounter: 'Song {n} of {total}',
      hiddenYear: 'year hidden',
      songNumber: 'Song {n}',
      finishNow: 'Finish game',

      // results
      resultsTitle: 'Results',
      resultWin: 'You won {player} : {computer}!',
      resultLose: 'The computer won {computer} : {player}.',
      resultDraw: 'A draw: {player} : {computer}.',
      replay: 'Play again',
      newSetup: 'New settings',
      noRounds: 'No rounds were played.',
      yourGuess: 'Your guess: {text}',
      sideNewer: 'newer',
      sideOlder: 'older',
      sideYear: '{year}',
      gaveUp: 'You gave up',
      toastEnded: 'Game ended early',
    },

    hu: {
      editor: 'Szerkesztő',
      consoleLink: 'Szerkesztő',
      setupLead: 'Egy telefon, mindenki körülötte.',
      stepOf: '{n}. lépés / {total}',
      step1Title: 'Források',
      step1Lead: 'Válaszd ki, mely katalógusokból játsszatok. Később más források is jöhetnek ide.',
      scopeHuHint: 'magyar színtér',
      scopeIntlHint: 'minden más',
      statusTitle: 'Milyen dalok? (megerősítés)',
      statusVerified: 'Megerősített év',
      statusVerifiedHint: 'ellenőrzött / megerősített',
      statusDisputed: 'Kétes',
      statusDisputedHint: 'a források ellentmondanak, bizonytalan év',
      songDetails: 'Dal részletei',
      checkSong: 'Mennyire biztos az év?',
      checkLoading: 'Bizonyítékok betöltése…',
      checkNoEvidence: 'Nincs tárolt bizonyíték ehhez a dalhoz.',
      checkAlternatives: 'Azonosítási jelöltek (az évet soha nem döntik el)',
      checkFailed: 'Nem sikerült betölteni a bizonyítékokat: {error}',
      statusVerifiedShort: 'ellenőrzött (MusicBrainz)',
      statusCorroboratedShort: 'megerősített (MusicBrainz + második forrás)',
      statusDisputedShort: 'vitatott – a források ellentmondanak',
      statusUnverifiedShort: 'ellenőrizetlen – az év csak tipp',
      statusRejectedShort: 'elutasított',

      correctAnswer: 'Helyes válasz',
      answerNewer: 'A dal ÚJABB, mint a mutatott év.',
      answerOlder: 'A dal RÉGEBBI, mint a mutatott év.',
      answerEqual: 'Ugyanaz az év, mint a mutatott (ebben a változatban hibának számít).',
      placements: 'Slágerlistás helyezések',
      startAnchorHint2:
        'A kezdő dal az évével együtt látszik, és elindítja a láncot; nem ad pontot. Minden dal után a viszonyítás az előbb felfedett dal évére lép.',
      chainHowItWorks:
        'Minden kör az előző dal évét mutatja; tippelj újabb vagy régebbi. Tipp után látszik a dal, a pontos dátum és a slágerlistás helyezések.',
      dealYear: 'Az app választ egy évet, aztán abból egy véletlen dalt',
      step2Title: 'Játékváltozat',
      step2Lead: 'Válaszd ki, hogyan játszotok.',
      step3Title: 'Beállítások',
      step3SubChain: 'SlágerLánc: honnan indul a lánc, és honnan jön a következő viszonyítás.',
      step3SubSort: 'SlágerSor: mi legyen véletlen a dalok kiosztásakor.',
      next: 'Tovább',
      nextStep: 'Tovább',
      back: 'Vissza',
      start: 'Játék indítása',
      moreSettings: 'További beállítások',
      extrasTitle: 'Extrák',

      databases: 'Adatbázisok',
      databasesHint:
        'A szerveren talált katalógusok. Tedd be a katalógust a játékba; a kipipált katalógusok dalai ismétlődések nélkül egyesülnek.',
      dbToggleHint: 'Ez a katalógus játékban',
      dbMissing: 'az adatbázis fájl nem található',
      dbNoYears: 'még nincsenek dalok',
      dbTop: 'Helyezések',
      dbNoCharts: 'Ebben a katalógusban nincsenek listás helyezések',
      dbNoRanked:
        'Ebben a katalógusban nincsenek év végi helyezések (csak sorrend szerinti listák); minden lejátszható dal bekerül',
      dbSongs: '{n} dal',
      dbPlayable: '{n} lejátszható',
      dbStreamable: '{n} előzetessel',
      dbYears: 'évek {from}–{to}',
      dbNoStream: 'Ebben az évtartományban nincs előzetessel rendelkező dal – adj hozzá YouTube-klipet a szerkesztőben',
      dbContributes: '{n} dal a játékban',
      chartTop: 'Top',
      chartYearFrom: 'Ettől',
      chartYearTo: 'Eddig',
      chartAny: 'Bármely',
      scopes: 'Zenei színtér',
      scopeHu: 'Magyar',
      scopeIntl: 'Nemzetközi',

      variantTitle: 'Játékváltozat',
      variantHint: 'Válaszd ki, hogyan játszotok.',
      variantChainTitle: 'SlágerLánc',
      variantChainDesc:
        'Idővonalas lánc: minden kör mutat egy viszonyítási évet/dátumot, és kitalálod, hogy a titkos dal újabb vagy régebbi. A viszonyítás körönként előre lép.',
      variantSortTitle: 'SlágerSor',
      variantSortDesc:
        'Egy telefon + papír, nincs mit válaszolni: az app lejátszik egy dalt, mindenki a saját rendezett listájára teszi, aztán felfedi.',

      startAnchorTitle: 'Honnan indul?',
      startAnchorHint:
        'A kezdő dal (vagy év) horgonyozza az első kört; az évével együtt látszik, és nem ad pontot.',
      seedRandom: 'Véletlen',
      seedYear: 'Egy évből',
      seedYearLabel: 'Kezdő év',

      dealModeTitle: 'Mi legyen véletlen?',
      dealModeHint:
        'Az app csak lejátssza és felfedi a dalokat; mindenki papíron rendezi őket. Körönként egy dal, egy játékban soha nem ismétlődik.',
      dealRandom: 'A dal teljesen véletlen',
      dealYear: 'Előbb egy év, aztán azon belül egy véletlen dal',
      revealYears: 'Mutasd az évet minden dal után (hogy a csoport sorba tudja tenni)',
      roundsTitle: 'Körök',

      pool: '{n} lejátszható dal felel meg · évek {from}–{to}',
      poolEmpty: 'Nincs a szűrőknek megfelelő lejátszható dal. Szélesítsd az éveket vagy a helyezéseket.',
      poolError: 'Nem sikerült felépíteni a játékot: {error}',
      loadError: 'Nem sikerült betölteni a játék adatait: {error}',
      startError: 'Nem sikerült elindítani a játékot: {error}',
      unreachable: 'Nem sikerült betölteni a dalt. Ellenőrizd a kapcsolatot, majd koppints újra a lejátszásra.',
      chooseDb: 'Tegyél legalább egy adatbázist a játékba.',
      chooseScope: 'Válassz legalább egy zenei színteret.',
      chooseStatus: 'Válassz legalább egy daltípust.',
      chartError: 'Egy adatbázis évtartománya érvénytelen.',
      yearError: 'Az „Ettől” év nem lehet későbbi, mint az „Eddig”.',

      seedTag: 'Kezdő dal',
      you: 'Te',
      computer: 'Gép',
      roundOf: '{n}. kör / {total}',
      listen: 'Hallgasd meg',
      listenHint: 'Koppints a lejátszásra, majd tippelj: újabb vagy régebbi ez a dal?',
      playAgain: 'Újra',
      playing: 'Szól…',
      paused: 'Megállítva',
      ended: 'Vége',
      audioError: 'A lejátszás nem sikerült – koppints a lejátszásra újra.',
      compareTo: 'Hasonlítsd ehhez: {date}',
      newer: 'Újabb',
      older: 'Régebbi',
      thanDate: 'mint ez a dátum',
      thanYear: 'mint ez az év',
      refineAnchor: 'Tudom a pontos megjelenési dátumot',
      refineAnchorHint:
        'Állítsd be az évet/hónapot/napot, ha emlékszel a valódi dátumra; az „újabb/régebbi” választ ehhez méri.',
      anchorYear: 'Év',
      anchorMonth: 'Hónap',
      anchorDay: 'Nap',
      challengeHint: 'Erről a dalról tudjuk a megjelenési dátumot. Melyik évben jelent meg?',
      guessYear: 'Év felfedése',
      yearRequired: 'Adj meg egy évet (1850–2100).',
      guessError: 'Nem sikerült ellenőrizni a tippet: {error}',
      correct: 'Talált!',
      wrong: 'Nem talált',
      revealed: 'Felfedve',
      nextRound: 'Következő dal',
      seeResults: 'Eredmények',
      endGame: 'Játék vége',
      revealGiveUp: 'Felfedés tipp nélkül',

      sortIntro:
        'Hallgasd meg, tedd a saját listádra, aztán lépj tovább. Az app megmondja, mi volt, hogy mindenki be tudja írni.',
      sortPlaceHint: 'Írd a dalt és az évet a papírlistádra időrendben.',
      sortContinue: 'Felfedés és tovább',
      sortLast: 'Felfedés és vége',
      sortStart: 'Az első dal kiosztása',
      sortNext: 'Következő dal',
      sortDoneText: '{n} dal, papíron rendezve. Hasonlítsátok össze a papírokat!',
      roundCounter: '{n}. dal / {total}',
      hiddenYear: 'év elrejtve',
      songNumber: '{n}. dal',
      finishNow: 'Játék vége',

      resultsTitle: 'Eredmények',
      resultWin: 'Megnyerted {player} : {computer} arányban!',
      resultLose: 'A gép nyert {computer} : {player} arányban.',
      resultDraw: 'Döntetlen: {player} : {computer}.',
      replay: 'Újra ugyanezt',
      newSetup: 'Új beállítások',
      noRounds: 'Nem volt kör.',
      yourGuess: 'Tipped: {text}',
      sideNewer: 'újabb',
      sideOlder: 'régebbi',
      sideYear: '{year}',
      gaveUp: 'Feladtad',
      toastEnded: 'A játék idő előtt véget ért',
    },
  };

  const STEP_SCREENS = ['step-sources', 'step-variant', 'step-settings'];
  const TOP_VALUES = [3, 5, 10, 20, 50];
  const VARIANTS = [
    { id: 'chain', titleKey: 'variantChainTitle', descKey: 'variantChainDesc' },
    { id: 'sort', titleKey: 'variantSortTitle', descKey: 'variantSortDesc' },
  ];
  const MONTHS = {
    en: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
    hu: ['jan.', 'feb.', 'márc.', 'ápr.', 'máj.', 'jún.', 'júl.', 'aug.', 'szept.', 'okt.', 'nov.', 'dec.'],
  };

  const state = {
    lang: 'en',
    meta: null,
    session: null,
    audio: null,
    step: 1,
    poolSeq: 0,
    lastReveal: null,
    pool: null,
    settings: {
      // name -> {enabled, top, from, to, sources: Set}
      databases: new Map(),
      kind: 'chain',
      seedMode: 'random',
      rounds: 10,
      dealMode: 'random',
      revealYears: true,
    },
  };

  // -------------------------------------------------------------------
  // Helpers

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  function t(key, vars = {}) {
    const dict = I18N[state.lang] || I18N.en;
    let text = dict[key] !== undefined ? dict[key] : I18N.en[key];
    if (text === undefined) text = key;
    for (const [name, value] of Object.entries(vars)) {
      text = text.split(`{${name}}`).join(String(value));
    }
    return text;
  }

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (char) => {
      switch (char) {
        case '&': return '&amp;';
        case '<': return '&lt;';
        case '>': return '&gt;';
        case '"': return '&quot;';
        default: return '&#39;';
      }
    });
  }

  function safeGet(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  function safeSet(key, value) {
    try {
      localStorage.setItem(key, String(value));
    } catch {
      /* ignore */
    }
  }

  function toast(message, type = '') {
    if (!message) return;
    const box = $('#toasts');
    if (!box) return;
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.textContent = message;
    box.appendChild(el);
    window.setTimeout(() => el.remove(), type === 'error' ? 6000 : 4000);
  }

  async function api(path, options = {}) {
    const headers = { Accept: 'application/json' };
    if (options.body !== undefined) headers['Content-Type'] = 'application/json';
    let response;
    try {
      response = await fetch(path, {
        ...options,
        headers,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
      });
    } catch (error) {
      throw new Error(error.message || 'network error');
    }
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (!response.ok) {
      throw new Error((data && data.detail) || `HTTP ${response.status}`);
    }
    return data;
  }

  function post(path, body = {}) {
    return api(path, { method: 'POST', body });
  }

  // -------------------------------------------------------------------
  // Formatting

  function formatDate(date) {
    if (!date) return '?';
    const months = MONTHS[state.lang] || MONTHS.en;
    if (date.precision === 'day' && date.day) {
      return `${date.year}. ${months[date.month - 1]} ${date.day}.`;
    }
    if (date.month) return `${date.year}. ${months[date.month - 1]}`;
    return String(date.year);
  }

  function chartSourceLabel(source) {
    const meta = state.meta?.source_labels?.[source];
    if (!meta) return source || '';
    return meta[state.lang === 'hu' ? 'label_hu' : 'label_en'] || source;
  }

  function formatYear(date) {
    return date ? String(date.year) : '?';
  }

  function yearRangeLabel(item) {
    const years = item.years || [];
    if (!years.length) return '';
    const first = years[0];
    const last = years[years.length - 1];
    return first === last ? String(first) : `${first}–${last}`;
  }

  // -------------------------------------------------------------------
  // Static text + language

  function applyStaticI18n() {
    $$('[data-i18n]').forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    const langBtn = $('#lang-toggle');
    if (langBtn) {
      langBtn.textContent = state.lang === 'en' ? 'HU' : 'EN';
      langBtn.setAttribute('aria-label', state.lang === 'en' ? 'Váltás magyarra' : 'Switch to English');
    }
  }

  function toggleLang() {
    state.lang = state.lang === 'en' ? 'hu' : 'en';
    safeSet('slagersor.lang', state.lang);
    applyStaticI18n();
    renderDatabases();
    renderVariants();
    renderSegmented();
    if (state.session) renderSession();
    if (state.step === 3) refreshPool();
  }

  // -------------------------------------------------------------------
  // Wizard steps

  function showScreen(name) {
    for (const screen of [...STEP_SCREENS, 'game', 'results']) {
      const el = $(`#${screen}`);
      if (el) el.hidden = screen !== name;
    }
  }

  function goStep(step) {
    state.step = Math.max(1, Math.min(3, step));
    safeSet('slagersor.gameStep', state.step);
    showScreen(STEP_SCREENS[state.step - 1]);
    window.scrollTo(0, 0);
    renderVariants();
    if (state.step === 3) refreshPool();
    else refreshSourcesSummary();
  }

  function selectedDatabases() {
    return [...state.settings.databases.entries()].filter(([, setting]) => setting.enabled);
  }

  function showSourcesError(message) {
    const box = $('#sources-error');
    if (!box) return;
    box.textContent = message || '';
    box.hidden = !message;
  }

  function scopes() {
    const result = [];
    if ($('#scope-hu')?.checked) result.push('hu');
    if ($('#scope-intl')?.checked) result.push('intl');
    return result;
  }

  function statuses() {
    const result = [];
    if ($('#status-verified')?.checked) result.push('verified', 'corroborated');
    if ($('#status-disputed')?.checked) result.push('disputed');
    return result;
  }

  function goVariantStep() {
    showSourcesError('');
    if (!selectedDatabases().length) {
      showSourcesError(t('chooseDb'));
      return;
    }
    if (!scopes().length) {
      showSourcesError(t('chooseScope'));
      return;
    }
    if (!statuses().length) {
      showSourcesError(t('chooseStatus'));
      return;
    }
    goStep(2);
  }

  function refreshSourcesSummary() {
    const next = $('#sources-next');
    if (next) next.disabled = selectedDatabases().length === 0;
  }

  // -------------------------------------------------------------------
  // Database cards (step 1)

  // One chart per database: the database metadata names the chart, which is
  // the primary label everywhere in the game setup.
  function databaseChartLabel(item) {
    const chart = item.overview?.chart || {};
    return chart.chart_name || (chart.chart_source ? chartSourceLabel(chart.chart_source) : '');
  }

  function databaseLabel(item) {
    const name = item.name;
    const chartLabel = databaseChartLabel(item);
    if (name === 'slagersor') return state.lang === 'hu' ? 'Saját katalógus' : 'Own catalog';
    if (chartLabel) {
      return chartLabel.length > 44 ? `${chartLabel.slice(0, 42)}…` : chartLabel;
    }
    return name;
  }

  function databaseTitle(item) {
    const chartLabel = databaseChartLabel(item);
    const labels = (item.overview?.sources || []).map(
      (source) =>
        source.chart_name ||
        state.meta?.source_labels?.[source.source]?.[state.lang === 'hu' ? 'label_hu' : 'label_en'] ||
        source.source
    );
    if (chartLabel) {
      const extra = labels.filter((label) => label && label !== chartLabel);
      return extra.length ? `${chartLabel} · ${extra.join(' · ')}` : chartLabel;
    }
    return labels.length ? labels.join(' · ') : databaseLabel(item);
  }

  function databaseSetting(item) {
    if (!state.settings.databases.has(item.name)) {
      const overview = item.overview || {};
      // One chart per database: pre-select the database's own chart.
      const chartSource = overview.chart?.chart_source;
      state.settings.databases.set(item.name, {
        enabled: false,
        top: 10,
        from: overview.playable_year_from ?? overview.year_from ?? 1960,
        to: overview.playable_year_to ?? overview.year_to ?? 2026,
        sources: new Set(chartSource ? [chartSource] : []),
      });
    }
    return state.settings.databases.get(item.name);
  }

  function renderDatabases() {
    const box = $('#db-list');
    if (!box || !state.meta) return;
    const items = state.meta.databases || [];
    const labels = state.meta.source_labels || {};
    if (!items.length) {
      box.innerHTML = `<p class="hint">${esc(t('poolEmpty'))}</p>`;
      return;
    }
    box.innerHTML = items
      .map((item) => {
        const setting = databaseSetting(item);
        const overview = item.overview || {};
        const rankedSources = (overview.sources || []).filter(
          (source) => !labels[source.source]?.ranked_only
        );
        const localSongs = state.pool?.by_database?.[item.name];
        const stats = [
          overview.song_count ? t('dbSongs', { n: overview.song_count }) : t('dbNoYears'),
          overview.playable_count ? t('dbPlayable', { n: overview.playable_count }) : '',
          overview.playable_year_from
            ? t('dbYears', { from: overview.playable_year_from, to: overview.playable_year_to })
            : '',
        ].filter(Boolean);
        const sourceRows = rankedSources.length
          ? `<div class="db-sources">${rankedSources
              .map((source) => {
                const meta = labels[source.source] || {};
                const checked = setting.sources.has(source.source) ? ' checked' : '';
                const min = source.year_from ?? setting.from;
                const max = source.year_to ?? setting.to;
                return `<label class="check db-source"><input type="checkbox" data-db-source="${esc(
                  source.source
                )}"${checked}${setting.enabled ? '' : ' disabled'}><span>${esc(
                  meta[state.lang === 'hu' ? 'label_hu' : 'label_en'] || source.source
                )}</span><small>${esc(t('dbSongs', { n: source.entries }))} · ${esc(
                  min === max ? String(min) : `${min}–${max}`
                )}</small></label>`;
              })
              .join('')}</div>`
          : overview.charted_count
          ? `<p class="hint">${esc(t('dbNoRanked'))}</p>`
          : `<p class="hint">${esc(t('dbNoCharts'))}</p>`;
        const topOptions = [
          `<option value="0">${esc(t('chartAny'))}</option>`,
          ...TOP_VALUES.map((value) => `<option value="${value}">${esc(t('chartTop'))} ${value}</option>`),
        ].join('');
        const noStream =
          item.status === 'ok' && overview.streamable_count === 0 && setting.enabled
            ? `<p class="hint warn">${esc(t('dbNoStream'))}</p>`
            : '';
        const contributes =
          localSongs !== undefined && setting.enabled
            ? `<span class="db-contributes">${esc(t('dbContributes', { n: localSongs }))}</span>`
            : '';
        return `<article class="db-card${setting.enabled ? ' enabled' : ''}${item.status !== 'ok' ? ' missing' : ''}" data-db-card="${esc(
          item.name
        )}">
          <label class="db-head">
            <input type="checkbox" data-db-toggle${setting.enabled ? ' checked' : ''} aria-label="${esc(
              t('dbToggleHint')
            )}">
            <span class="db-titles">
              <strong>${esc(databaseLabel(item))}</strong>
              <span class="db-sub">${esc(databaseTitle(item))}</span>
            </span>
            <span class="db-version">${esc(item.version || '')}</span>
          </label>
          <p class="db-stats">${esc(stats.join(' · '))}${
            item.status !== 'ok' ? ` · ${esc(t('dbMissing'))}` : ''
          } ${contributes}</p>
          ${item.status === 'ok' ? sourceRows : ''}
          ${
            item.status === 'ok'
              ? `<div class="db-controls">
                  <label class="field small">
                    <span>${esc(t('chartTop'))}</span>
                    <select data-db-top${setting.enabled && rankedSources.length ? '' : ' disabled'}>${topOptions}</select>
                  </label>
                  <label class="field small">
                    <span>${esc(t('chartYearFrom'))}</span>
                    <input type="number" min="1850" max="2100" inputmode="numeric" data-db-from value="${setting.from}"${
                      setting.enabled ? '' : ' disabled'
                    }>
                  </label>
                  <label class="field small">
                    <span>${esc(t('chartYearTo'))}</span>
                    <input type="number" min="1850" max="2100" inputmode="numeric" data-db-to value="${setting.to}"${
                      setting.enabled ? '' : ' disabled'
                    }>
                  </label>
                </div>`
              : ''
          }
          ${noStream}
        </article>`;
      })
      .join('');
    for (const item of items) {
      const card = box.querySelector(`[data-db-card="${CSS.escape(item.name)}"]`);
      const setting = state.settings.databases.get(item.name);
      if (!card || !setting) continue;
      const top = card.querySelector('[data-db-top]');
      if (top) top.value = String(setting.top);
    }
    refreshSourcesSummary();
  }

  // -------------------------------------------------------------------
  // Variant cards (step 2) + settings visibility (step 3)

  function renderVariants() {
    const box = $('#variant-list');
    if (box) {
      box.innerHTML = VARIANTS.map(
        (variant) => `<button type="button" class="variant-card${
          state.settings.kind === variant.id ? ' selected' : ''
        }" data-variant="${variant.id}" role="radio" aria-checked="${state.settings.kind === variant.id}">
          <strong>${esc(t(variant.titleKey))}</strong>
          <span>${esc(t(variant.descKey))}</span>
        </button>`
      ).join('');
    }
    const chain = $('#chain-settings');
    const sort = $('#sort-settings');
    if (chain) chain.hidden = state.settings.kind !== 'chain';
    if (sort) sort.hidden = state.settings.kind !== 'sort';
    const seedYear = $('#seed-year-field');
    if (seedYear) seedYear.hidden = state.settings.seedMode !== 'year';
    const sub = $('#step3-sub');
    if (sub) sub.textContent = t(state.settings.kind === 'sort' ? 'step3SubSort' : 'step3SubChain');
    const title = $('#step3-title');
    if (title) {
      title.textContent = `${t('step3Title')} · ${t(
        state.settings.kind === 'sort' ? 'variantSortTitle' : 'variantChainTitle'
      )}`;
    }
    $$('.step-counter').forEach((el) => {
      el.textContent = t('stepOf', { n: state.step, total: 3 });
    });
  }

  function renderSegmented() {
    const seedRow = $('#seed-mode');
    if (seedRow) {
      seedRow.querySelectorAll('button').forEach((button) => {
        button.setAttribute('aria-pressed', String(state.settings.seedMode === button.dataset.seed));
      });
    }
    const dealRow = $('#deal-mode');
    if (dealRow) {
      dealRow.querySelectorAll('button').forEach((button) => {
        button.setAttribute('aria-pressed', String(state.settings.dealMode === button.dataset.deal));
      });
    }
    const roundsRow = $('#rounds');
    if (roundsRow) {
      roundsRow.querySelectorAll('button').forEach((button) => {
        button.setAttribute('aria-pressed', String(state.settings.rounds === Number(button.dataset.rounds)));
      });
    }
  }



  // -------------------------------------------------------------------
  // Setup body (shared by the pool preview and the game start)

  function collectedChartFilters() {
    const charts = [];
    const ranges = {};
    for (const [name, setting] of state.settings.databases.entries()) {
      if (!setting.enabled) continue;
      const from = Number(setting.from);
      const to = Number(setting.to);
      if (!Number.isFinite(from) || !Number.isFinite(to) || from > to) continue;
      const item = state.meta.databases.find((entry) => entry.name === name);
      const ranked = (item?.overview?.sources || []).filter(
        (source) => !state.meta.source_labels?.[source.source]?.ranked_only
      );
      const chosen = ranked.filter((source) => setting.sources.has(source.source));
      if (chosen.length) {
        for (const source of chosen) {
          charts.push({ source: source.source, top: setting.top });
          ranges[source.source] = { from, to };
        }
      } else {
        charts.push({ source: null, top: setting.top });
      }
    }
    return { charts, chartYearRanges: ranges };
  }

  function buildSetupBody() {
    const { charts, chartYearRanges } = collectedChartFilters();
    const enabled = selectedDatabases();
    const databaseYears = {};
    let from = null;
    let to = null;
    for (const [name, setting] of enabled) {
      const start = Number(setting.from);
      const end = Number(setting.to);
      databaseYears[name] = { from: start, to: end };
      from = from === null ? start : Math.min(from, start);
      to = to === null ? end : Math.max(to, end);
    }
    return {
      kind: state.settings.kind,
      deal_mode: state.settings.dealMode,
      deal_year: null,
      reveal_years: $('#reveal-years')?.checked ?? true,
      databases: enabled.map(([name]) => name),
      year_from: from ?? 1960,
      year_to: to ?? 2026,
      database_years: databaseYears,
      scopes: scopes(),
      charts,
      chart_year_ranges: chartYearRanges,
      rounds: state.settings.rounds,
      seed_mode: state.settings.seedMode,
      seed_year: Number($('#seed-year')?.value || 1975),
      statuses: statuses(),
    };
  }

  // -------------------------------------------------------------------
  // Pool preview (step 3)

  let poolTimer = null;

  function refreshPool() {
    if (poolTimer) window.clearTimeout(poolTimer);
    poolTimer = window.setTimeout(loadPool, 220);
  }

  async function loadPool() {
    const summary = $('#pool-summary');
    const startBtn = $('#start-btn');
    if (!summary) return;
    const body = buildSetupBody();
    const seq = ++state.poolSeq;
    if (!body.databases.length) {
      state.pool = null;
      summary.className = 'pool-summary warn';
      summary.textContent = t('chooseDb');
      if (startBtn) startBtn.disabled = true;
      renderDatabases();
      return;
    }
    try {
      const result = await post('/api/game/setup', body);
      if (seq !== state.poolSeq) return;
      const all = await post('/api/game/setup?all_playable=1', body);
      state.pool = { ...result, by_database: all.by_database || {} };
      renderDatabases();
      if (result.playable > 0) {
        summary.className = 'pool-summary';
        summary.textContent = t('pool', {
          n: result.playable,
          from: result.years?.[0] ?? body.year_from,
          to: result.years?.[1] ?? body.year_to,
        });
        if (startBtn) startBtn.disabled = false;
      } else {
        summary.className = 'pool-summary warn';
        summary.textContent = result.error ? t('poolError', { error: result.error }) : t('poolEmpty');
        if (startBtn) startBtn.disabled = true;
      }
    } catch (error) {
      if (seq !== state.poolSeq) return;
      summary.className = 'pool-summary warn';
      summary.textContent = t('poolError', { error: error.message });
      if (startBtn) startBtn.disabled = true;
    }
  }

  // -------------------------------------------------------------------
  // Start the game

  async function startGame() {
    const errorBox = $('#setup-error');
    if (errorBox) errorBox.hidden = true;
    const body = buildSetupBody();
    if (!body.databases.length) return showSetupError(t('chooseDb'));
    if (!body.scopes.length) return showSetupError(t('chooseScope'));
    for (const [name, range] of Object.entries(body.database_years)) {
      if (!Number.isFinite(range.from) || !Number.isFinite(range.to) || range.from > range.to) {
        return showSetupError(`${t('chartError')} (${name})`);
      }
    }
    if (body.year_from > body.year_to) return showSetupError(t('yearError'));
    const startBtn = $('#start-btn');
    if (startBtn) startBtn.disabled = true;
    try {
      const session = await post('/api/game/sessions', body);
      state.session = session;
      safeSet('slagersor.game', session.id);
      goGame();
    } catch (error) {
      toast(t('startError', { error: error.message }), 'error');
      showSetupError(t('startError', { error: error.message }));
    } finally {
      if (startBtn) startBtn.disabled = false;
    }
  }

  function showSetupError(message) {
    const box = $('#setup-error');
    if (!box) return;
    box.textContent = message;
    box.hidden = false;
    box.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  // -------------------------------------------------------------------
  // Loading and saving the game session

  function goGame() {
    showScreen('game');
    renderSession();
  }

  function goSetup() {
    state.session = null;
    safeSet('slagersor.game', '');
    goStep(1);
  }

  async function loadMeta() {
    try {
      state.meta = await api('/api/game/meta');
    } catch (error) {
      toast(t('loadError', { error: error.message }), 'error');
      return;
    }
    for (const item of state.meta.databases || []) {
      if (item.status === 'ok') databaseSetting(item);
    }
    renderDatabases();
    renderVariants();
    renderSegmented();
    refreshSourcesSummary();
  }

  async function resumeGame() {
    const id = safeGet('slagersor.game');
    if (!id) return false;
    try {
      const session = await api(`/api/game/sessions/${encodeURIComponent(id)}`);
      state.session = session;
      goGame();
      return true;
    } catch {
      safeSet('slagersor.game', '');
      return false;
    }
  }

  // -------------------------------------------------------------------
  // Session rendering

  function renderSession() {
    const session = state.session;
    if (!session) return;
    if (session.status === 'finished') {
      renderResults();
      return;
    }
    showScreen('game');
    const scoreBar = $('.score-bar');
    if (scoreBar) scoreBar.hidden = session.kind === 'sort';
    if (session.kind === 'sort') {
      renderSortSession();
      return;
    }
    renderChainSession();
  }

  function renderChainSession() {
    const session = state.session;
    const player = $('#score-player');
    const computer = $('#score-computer');
    if (player) player.textContent = session.player_score;
    if (computer) computer.textContent = session.computer_score;
    const label = $('#round-label');
    if (label) {
      const active = session.active_round;
      const number = active ? active.number : Math.min(session.round_number, session.rounds_total);
      label.textContent = t('roundOf', { n: number, total: session.rounds_total });
    }
    const fill = $('#progress-fill');
    if (fill) fill.style.width = `${Math.min(100, (session.rounds.length / session.rounds_total) * 100)}%`;
    const seedCard = $('#seed-card');
    if (seedCard) {
      const seed = session.seed;
      seedCard.hidden = !seed;
      if (seed) {
        $('#seed-title').textContent = seed.title;
        $('#seed-artist').textContent = seed.artist;
        $('#seed-year').textContent =
          formatYear(seed.date) + (seed.date && seed.date.month ? ` · ${formatDate(seed.date)}` : '');
      }
    }
    const slot = $('#round-slot');
    const actions = $('#actions');
    if (!slot || !actions) return;
    if (!session.rounds.length && !session.active_round) {
      slot.innerHTML = `<div class="listen-card">
        <span class="tag">${esc(t('seedTag'))}</span>
        <p class="listen-title">${esc(session.seed ? session.seed.title : '')}</p>
        <span class="muted">${esc(session.seed ? session.seed.artist : '')}</span>
        <span class="year-big">${esc(session.seed ? formatDate(session.seed.date) : '')}</span>
        <p class="guess-intro">${esc(t('listenHint'))}</p>
      </div>`;
      actions.innerHTML = `<button class="btn primary big" id="first-round">${esc(t('listen'))} ▶</button>`;
      $('#first-round')?.addEventListener('click', () => startRound(true));
      return;
    }
    const round = session.active_round;
    const last = session.rounds[session.rounds.length - 1];
    if (!round) {
      renderRevealed(last);
      return;
    }
    renderActiveRound(round);
  }

  function renderSortSession() {
    const session = state.session;
    const label = $('#round-label');
    if (label) {
      label.textContent = t('roundCounter', {
        n: Math.min(session.rounds.length + 1, session.rounds_total),
        total: session.rounds_total,
      });
    }
    const fill = $('#progress-fill');
    if (fill) fill.style.width = `${Math.min(100, (session.rounds.length / session.rounds_total) * 100)}%`;
    const seedCard = $('#seed-card');
    if (seedCard) seedCard.hidden = true;
    const slot = $('#round-slot');
    const actions = $('#actions');
    if (!slot || !actions) return;
    if (!session.rounds.length && !session.active_round) {
      slot.innerHTML = `<div class="listen-card"><p class="listen-title">${esc(t('sortIntro'))}</p></div>`;
      actions.innerHTML = `<button class="btn primary big" id="sort-first" type="button">▶ ${esc(t('sortStart'))}</button>`;
      $('#sort-first')?.addEventListener('click', () => startRound(true));
      return;
    }
    if (session.active_round) {
      const round = session.active_round;
      slot.innerHTML = `<div class="listen-card">
        <p class="listen-title">${esc(t('sortPlaceHint'))}</p>
        <button class="play-big" id="round-play" type="button" aria-label="${esc(t('playAgain'))}">▶</button>
        <button class="btn small" id="round-replay" type="button">↻ ${esc(t('playAgain'))}</button>
        <span class="audio-state" id="audio-state"></span>
      </div>`;
      $('#round-play')?.addEventListener('click', () => playToken(round.token, true));
      $('#round-replay')?.addEventListener('click', () => playToken(round.token, true));
      const last = session.rounds.length + 1 >= session.rounds_total;
      actions.innerHTML = `<button class="btn primary big" id="sort-reveal" type="button">${esc(
        last ? t('sortLast') : t('sortContinue')
      )}</button>`;
      $('#sort-reveal')?.addEventListener('click', revealSortRound);
      playToken(round.token, false);
      return;
    }
    const lastRound = session.rounds[session.rounds.length - 1];
    if (lastRound) {
      const song = lastRound.song;
      const hideYear = session.config && session.config.reveal_years === false;
      slot.innerHTML = `<div class="reveal-card">
        <span class="reveal-badge correct">${esc(t('songNumber', { n: lastRound.number }))}</span>
        <span class="song-title">${esc(song.title)}</span>
        <span class="song-artist">${esc(song.artist)}</span>
        ${
          hideYear
            ? `<span class="song-date">${esc(t('hiddenYear'))}</span>`
            : `<span class="song-year">${esc(formatYear(song.date))}</span>
               <span class="song-date">${esc(formatDate(song.date))}</span>`
        }
        ${renderCheckPanel()}
      </div>`;
    }
    $('#song-check-btn')?.addEventListener('click', loadSongCheck);
    const hasMore = session.rounds.length < session.rounds_total;
    actions.innerHTML = `<button class="btn primary big" id="sort-next" type="button">${esc(
      hasMore ? t('sortNext') : t('replay')
    )}</button>`;
    $('#sort-next')?.addEventListener('click', () => (hasMore ? startRound(false) : replay()));
  }

  async function revealSortRound() {
    if (!state.session) return;
    try {
      const result = await api(`/api/game/sessions/${state.session.id}/reveal`, {
        method: 'POST',
        body: {},
      });
      state.session = result.game;
      state.lastReveal = {
        song: result.result?.song || null,
        number: result.result?.number || null,
        correct: null,
      };
      renderSortSession();
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
    }
  }

  // "How sure is this song?" – the year plus the evidence sources the catalog
  // has for it (MusicBrainz, Wikidata, manual lock…). Identification rows
  // (Discogs/YouTube/LLM) are listed separately and never decide the year.
  async function loadSongCheck() {
    const reveal = state.lastReveal;
    const box = $('#song-check');
    if (!reveal || !reveal.song || !box) return;
    const songId = reveal.song.id;
    box.innerHTML = `<span class="check-loading"><span class="spinner"></span> ${esc(t('checkLoading'))}</span>`;
    try {
      const detail = await api(`/api/songs/${songId}`);
      if (!state.lastReveal || state.lastReveal.song.id !== songId) return;
      const yearRows = (detail.evidence || []).filter((item) => item.kind !== 'identification');
      const identification = (detail.evidence || []).filter((item) => item.kind === 'identification');
      const statusNote = {
        verified: t('statusVerifiedShort'),
        corroborated: t('statusCorroboratedShort'),
        disputed: t('statusDisputedShort'),
        unverified: t('statusUnverifiedShort'),
        rejected: t('statusRejectedShort'),
      }[detail.year_status] || detail.year_status;
      const rows = yearRows
        .map(
          (item) => `<li class="check-row"><strong>${esc(item.source)}</strong>
            <span>${esc(item.proposed_year ?? '—')}${
              item.proposed_date ? ` · ${esc(item.proposed_date)}` : ''
            }</span>
            <span class="hint">${esc((item.detail || '').slice(0, 160))}</span></li>`
        )
        .join('');
      const alt = identification
        .map((item) => `<li class="check-row hint">${esc(item.source)}: ${esc((item.detail || '').slice(0, 120))}</li>`)
        .join('');
      box.innerHTML = `<div class="check-summary">
          <span class="year-big">${esc(detail.year ?? '—')}</span>
          <span class="check-status">${esc(statusNote)}</span>
          ${detail.year_locked ? `<span class="tag">${esc(t('lockedBadge'))}</span>` : ''}
        </div>
        ${rows ? `<ul class="check-list">${rows}</ul>` : `<p class="hint">${esc(t('checkNoEvidence'))}</p>`}
        ${alt ? `<p class="tag">${esc(t('checkAlternatives'))}</p><ul class="check-list">${alt}</ul>` : ''}`;
    } catch (error) {
      box.innerHTML = `<p class="hint">${esc(t('checkFailed', { error: error.message }))}</p>`;
    }
  }

  function renderCheckPanel() {
    const reveal = state.lastReveal;
    if (!reveal || !reveal.song) return '';
    return `<div class="check-panel">
        <button type="button" class="btn ghost small" id="song-check-btn">${esc(t('checkSong'))}</button>
        <div id="song-check" class="song-check"></div>
      </div>`;
  }

  function renderActiveRound(round) {
    const slot = $('#round-slot');
    const actions = $('#actions');
    const challenge = round.verse_challenge;
    const defaultLabel = round.default_date ? formatDate(round.default_date) : '';
    const monthOptions = MONTHS[state.lang]
      .map(
        (name, index) =>
          `<option value="${index + 1}"${round.default_date?.month === index + 1 ? ' selected' : ''}>${esc(name)}</option>`
      )
      .join('');
    slot.innerHTML = `<div class="listen-card">
      <p class="listen-title">${esc(t('listenHint'))}</p>
      <button class="play-big" id="round-play" type="button" aria-label="${esc(t('playAgain'))}">▶</button>
      <button class="btn small" id="round-replay" type="button">↻ ${esc(t('playAgain'))}</button>
      <span class="audio-state" id="audio-state"></span>
      ${
        challenge
          ? `<p class="guess-intro">${esc(t('challengeHint'))}</p>`
          : `<div class="default-date"><span>${esc(t('compareTo', { date: defaultLabel }))}</span><strong>${esc(
              defaultLabel
            )}</strong></div>
        <details class="anchor-details">
          <summary>${esc(t('refineAnchor'))}</summary>
          <div class="field-row">
            <label class="field">
              <span>${esc(t('anchorYear'))}</span>
              <input id="anchor-year" type="number" inputmode="numeric" min="1850" max="2100" value="${esc(
                round.default_date?.year ?? ''
              )}">
            </label>
            <label class="field">
              <span>${esc(t('anchorMonth'))}</span>
              <select id="anchor-month">${monthOptions}</select>
            </label>
            <label class="field">
              <span>${esc(t('anchorDay'))}</span>
              <input id="anchor-day" type="number" inputmode="numeric" min="1" max="31" value="${esc(
                round.default_date?.day || ''
              )}">
            </label>
          </div>
          <p class="hint">${esc(t('refineAnchorHint'))}</p>
        </details>`
      }
    </div>`;
    if (challenge) {
      actions.innerHTML = `<div class="year-input-row">
          <input id="year-guess" type="number" inputmode="numeric" min="1850" max="2100" placeholder="YYYY" aria-label="${esc(t('challengeHint'))}">
          <button class="btn primary" id="guess-year" type="button">${esc(t('guessYear'))}</button>
        </div>
        <button class="btn ghost" id="skip-btn" type="button">${esc(t('revealGiveUp'))}</button>`;
      $('#guess-year')?.addEventListener('click', submitYearGuess);
      $('#skip-btn')?.addEventListener('click', giveUp);
      $('#year-guess')?.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') submitYearGuess();
      });
    } else {
      const noun = round.default_date?.precision === 'day' ? t('thanDate') : t('thanYear');
      actions.innerHTML = `<div class="guess-row">
        <button class="guess-btn newer" id="guess-newer" type="button"><span class="arrow">▲</span>${esc(t('newer'))}<small>${esc(
          noun
        )}</small></button>
        <button class="guess-btn older" id="guess-older" type="button"><span class="arrow">▼</span>${esc(t('older'))}<small>${esc(
          noun
        )}</small></button>
      </div>`;
      $('#guess-newer')?.addEventListener('click', () => submitGuess('newer'));
      $('#guess-older')?.addEventListener('click', () => submitGuess('older'));
    }
    $('#round-play')?.addEventListener('click', () => playToken(round.token, true));
    $('#round-replay')?.addEventListener('click', () => playToken(round.token, true));
    playToken(round.token, false);
  }

  function setGuessEnabled(enabled) {
    $$('.guess-btn').forEach((button) => {
      button.disabled = !enabled;
    });
    const yearBtn = $('#guess-year');
    if (yearBtn) yearBtn.disabled = !enabled;
  }

  function answerLine(round) {
    const anchor = round.guess && round.guess.anchor;
    const answer = round.answer;
    if (answer === 'newer') return t('answerNewer');
    if (answer === 'older') return t('answerOlder');
    if (answer === 'equal') return t('answerEqual');
    return '';
  }

  function placementsList(song) {
    const entries = song.placements || [];
    if (!entries.length) return '';
    return `<div class="reveal-placements"><span class="tag">${esc(t('placements'))}</span>${entries
      .map(
        (entry) =>
          `<span class="chart-badge ${entry.rank === null ? 'duration' : 'ranked'}">${esc(
            chartSourceLabel(entry.source)
          )} ${esc(entry.year)}${entry.rank === null ? '' : ` · #${entry.rank}`}</span>`
      )
      .join('')}</div>`;
  }

  function renderRevealed(round) {
    if (round) {
      state.lastReveal = { song: round.song, number: round.number, correct: round.correct };
    }
    const slot = $('#round-slot');
    const actions = $('#actions');
    if (!round) {
      slot.innerHTML = '';
      actions.innerHTML = '';
      return;
    }
    const song = round.song;
    const badgeText = round.correct
      ? t('correct')
      : round.guess && round.guess.reason === 'gave_up'
      ? t('revealed')
      : t('wrong');
    const anchor = round.anchor;
    slot.innerHTML = `<div class="reveal-card">
      <span class="reveal-badge ${round.correct ? 'correct' : 'wrong'}">${esc(badgeText)}</span>
      <span class="song-title">${esc(song.title)}</span>
      <span class="song-artist">${esc(song.artist)}</span>
      <span class="song-year">${esc(formatYear(song.date))}</span>
      <span class="song-date">${esc(formatDate(song.date))}</span>
      ${
        anchor
          ? `<span class="reveal-compare">${esc(t('compareTo', { date: formatDate(anchor) }))} · ${esc(
              t('yourGuess', { text: guessText(round) })
            )}</span>`
          : `<span class="reveal-compare">${esc(t('yourGuess', { text: guessText(round) }))}</span>`
      }
      <span class="correct-answer">${esc(t('correctAnswer'))}: ${esc(answerLine(round))}</span>
      ${placementsList(song)}
      ${renderCheckPanel()}
    </div>`;
    $('#song-check-btn')?.addEventListener('click', loadSongCheck);
    const hasMore = state.session.rounds.length < state.session.rounds_total;
    actions.innerHTML = `<button class="btn primary big" id="next-round" type="button">${esc(
      hasMore ? t('nextRound') : t('seeResults')
    )}</button>`;
    $('#next-round')?.addEventListener('click', nextRound);
  }

  function guessText(round) {
    const guess = round.guess || {};
    if (guess.reason === 'gave_up') return t('gaveUp');
    if (guess.year) return t('sideYear', { year: guess.year });
    if (guess.side === 'newer') return t('sideNewer');
    if (guess.side === 'older') return t('sideOlder');
    return '—';
  }

  function renderResults() {
    const session = state.session;
    if (!session) return;
    showScreen('results');
    const hero = $('#result-hero');
    if (hero) {
      if (session.kind === 'sort') {
        hero.textContent = t('sortDoneText', { n: session.rounds.length });
      } else if (session.result === 'player') {
        hero.textContent = t('resultWin', { player: session.player_score, computer: session.computer_score });
      } else if (session.result === 'computer') {
        hero.textContent = t('resultLose', { player: session.player_score, computer: session.computer_score });
      } else {
        hero.textContent = t('resultDraw', { player: session.player_score, computer: session.computer_score });
      }
    }
    const list = $('#result-list');
    if (list) {
      if (!session.rounds.length) {
        list.innerHTML = `<li><span class="num">·</span><span>${esc(t('noRounds'))}</span></li>`;
      } else {
        const hideYears = session.kind === 'sort' && session.config && session.config.reveal_years === false;
        list.innerHTML = session.rounds
          .map(
            (round) => `<li>
              <span class="num">${round.number}</span>
              <span class="res-title">${esc(round.song.title)}</span>
              <span class="res-artist">${esc(round.song.artist)}</span>
              <span class="res-year ${session.kind === 'sort' ? '' : round.correct ? 'res-ok' : 'res-x'}">${esc(
                hideYears ? '—' : formatYear(round.song.date)
              )}</span>
            </li>`
          )
          .join('');
      }
    }
  }

  // -------------------------------------------------------------------
  // Audio

  async function playToken(token, userGesture) {
    const audio = state.audio;
    if (!audio) return;
    setAudioState(t('playing'));
    try {
      const result = await api(`/api/game/preview/${encodeURIComponent(token)}`);
      if (!result.preview_url) throw new Error(t('unreachable'));
      audio.src = result.preview_url;
      audio.load();
      if (userGesture) await audio.play();
      else await audio.play().catch(() => setAudioState(t('paused')));
    } catch (error) {
      setAudioState(t('audioError'));
      toast(t('unreachable'), 'error');
    }
  }

  function setAudioState(text) {
    const el = $('#audio-state');
    if (el) el.textContent = text || '';
  }

  // -------------------------------------------------------------------
  // Round flow

  async function startRound(first) {
    if (!state.session) return;
    try {
      state.session = await post(`/api/game/sessions/${state.session.id}/round`);
      if (state.session.status === 'finished') {
        renderResults();
        return;
      }
      renderSession();
      const token = state.session.active_round?.token;
      if (token) playToken(token, true);
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
    }
  }

  async function nextRound() {
    return startRound(false);
  }

  async function submitGuess(side) {
    if (!state.session) return;
    setGuessEnabled(false);
    const anchor = {};
    const year = $('#anchor-year')?.value?.trim();
    const month = $('#anchor-month')?.value;
    const day = $('#anchor-day')?.value?.trim();
    if (year) {
      anchor.guess_year = Number(year);
      if (month) anchor.guess_month = Number(month);
      if (day) anchor.guess_day = Number(day);
    }
    try {
      const result = await post(`/api/game/sessions/${state.session.id}/guess`, { side, ...anchor });
      state.session = result.game;
      // Always go straight to the details: song, exact date and the correct answer.
      renderSession();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
      setGuessEnabled(true);
    }
  }

  async function submitYearGuess() {
    const input = $('#year-guess');
    const year = Number(input?.value);
    if (!year || year < 1850 || year > 2100) {
      toast(t('yearRequired'), 'error');
      return;
    }
    setGuessEnabled(false);
    try {
      const result = await post(`/api/game/sessions/${state.session.id}/guess-year`, { year });
      state.session = result.game;
      renderSession();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
      setGuessEnabled(true);
    }
  }

  async function giveUp() {
    if (!state.session) return;
    try {
      const result = await api(`/api/game/sessions/${state.session.id}/reveal`, {
        method: 'POST',
        body: {},
      });
      state.session = result.game;
      renderSession();
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
    }
  }

  async function endGame() {
    if (!state.session) return;
    if (!window.confirm(`${t('toastEnded')}?`)) return;
    try {
      state.session = await post(`/api/game/sessions/${state.session.id}/finish`);
      toast(t('toastEnded'));
      renderResults();
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
    }
  }

  async function replay() {
    if (!state.session) return;
    try {
      state.session = await post(`/api/game/sessions/${state.session.id}/replay`);
      goGame();
    } catch (error) {
      toast(t('startError', { error: error.message }), 'error');
    }
  }

  // -------------------------------------------------------------------
  // Events

  function bindEvents() {
    state.audio = $('#audio');
    if (state.audio) {
      state.audio.addEventListener('playing', () => setAudioState(t('playing')));
      state.audio.addEventListener('pause', () => {
        if (state.audio && !state.audio.ended) setAudioState(t('paused'));
      });
      state.audio.addEventListener('ended', () => setAudioState(t('ended')));
      state.audio.addEventListener('error', () => {
        if (state.audio?.getAttribute('src')) setAudioState(t('audioError'));
      });
    }

    $('#lang-toggle')?.addEventListener('click', toggleLang);
    $('#sources-next')?.addEventListener('click', goVariantStep);
    $('#variant-back')?.addEventListener('click', () => goStep(1));
    $('#variant-next')?.addEventListener('click', () => goStep(3));
    $('#settings-back')?.addEventListener('click', () => goStep(2));
    $('#start-btn')?.addEventListener('click', startGame);
    $('#end-game')?.addEventListener('click', endGame);
    $('#replay-btn')?.addEventListener('click', replay);
    $('#setup-btn')?.addEventListener('click', goSetup);

    $('#db-list')?.addEventListener('change', (event) => {
      const card = event.target.closest('[data-db-card]');
      if (!card) return;
      const name = card.dataset.dbCard;
      const setting = state.settings.databases.get(name);
      if (!setting) return;
      const target = event.target;
      if (target.matches('[data-db-toggle]')) {
        setting.enabled = target.checked;
        const item = state.meta.databases.find((entry) => entry.name === name);
        const ranked = (item?.overview?.sources || []).filter(
          (source) => !state.meta.source_labels?.[source.source]?.ranked_only
        );
        if (setting.enabled && !setting.sources.size) {
          for (const source of ranked) setting.sources.add(source.source);
        }
      } else if (target.matches('[data-db-source]')) {
        if (target.checked) setting.sources.add(target.dataset.dbSource);
        else setting.sources.delete(target.dataset.dbSource);
      } else if (target.matches('[data-db-top]')) {
        setting.top = Number(target.value || 0);
      } else {
        return;
      }
      renderDatabases();
      if (state.step === 3) refreshPool();
    });
    $('#db-list')?.addEventListener('input', (event) => {
      const card = event.target.closest('[data-db-card]');
      if (!card) return;
      const setting = state.settings.databases.get(card.dataset.dbCard);
      if (!setting) return;
      if (event.target.matches('[data-db-from]')) setting.from = event.target.value.trim();
      else if (event.target.matches('[data-db-to]')) setting.to = event.target.value.trim();
      else return;
      if (state.step === 3) refreshPool();
    });

    $('#variant-list')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-variant]');
      if (!button) return;
      state.settings.kind = button.dataset.variant;
      renderVariants();
      renderSegmented();
      if (state.step === 3) refreshPool();
    });

    $('#seed-mode')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-seed]');
      if (!button) return;
      state.settings.seedMode = button.dataset.seed;
      renderVariants();
      renderSegmented();
    });
    $('#seed-year')?.addEventListener('input', () => {
      if (state.step === 3) refreshPool();
    });

    $('#deal-mode')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-deal]');
      if (!button) return;
      state.settings.dealMode = button.dataset.deal;
      renderVariants();
      renderSegmented();
    });
    $('#reveal-years')?.addEventListener('change', (event) => {
      state.settings.revealYears = event.target.checked;
    });

    $('#rounds')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-rounds]');
      if (!button) return;
      state.settings.rounds = Number(button.dataset.rounds);
      renderSegmented();
      if (state.step === 3) refreshPool();
    });

    for (const id of ['#status-verified', '#status-disputed']) {
      $(id)?.addEventListener('change', () => {
        if (state.step === 1) refreshSourcesSummary();
        if (state.step === 3) refreshPool();
      });
    }
    for (const id of ['#scope-hu', '#scope-intl']) {
      $(id)?.addEventListener('change', () => {
        if (state.step === 1) refreshSourcesSummary();
        if (state.step === 3) refreshPool();
      });
    }
  }

  // -------------------------------------------------------------------
  // Boot

  async function init() {
    const saved = safeGet('slagersor.lang');
    if (saved === 'hu' || saved === 'en') state.lang = saved;
    applyStaticI18n();
    bindEvents();
    await loadMeta();
    const resumed = await resumeGame();
    if (resumed) return;
    let savedStep = Number(safeGet('slagersor.gameStep') || 1);
    if (!Number.isFinite(savedStep) || savedStep < 1 || savedStep > 3) savedStep = 1;
    if (!selectedDatabases().length) savedStep = 1;
    goStep(savedStep);
  }

  document.addEventListener('DOMContentLoaded', init);
})();
