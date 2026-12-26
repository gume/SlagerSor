/* SlágerSor party game — vanilla JS, mobile first, no build step */
(() => {
  'use strict';

  const I18N = {
    en: {
      editor: 'Collection console',
      dbToggleHint: 'Put this catalog in the game',
      variantTitle: 'Game variant',
      variantHint: "Choose how you play. The variant's own settings appear below it.",
      variantChainTitle: 'SlágerLánc',
      variantChainDesc:
        'A timeline chain: each round shows a reference year/date and you guess whether the secret song is newer or older. The anchor moves forward after every round.',
      variantSortTitle: 'SlágerSor',
      variantSortDesc:
        'One phone + paper, no guessing: the app plays a song, everyone places it on their own sorted list. Nothing to answer, only songs.',
      dealModeTitle: 'How are the songs dealt?',
      dealModeHint:
        'Everyone sorts the songs on paper; the app only plays and reveals them. One song per round, never twice in the same game.',
      dealRandom: 'Fully random songs',
      dealYear: 'A random year, then random songs from there',
      dealEra: 'One song per year around a random center year',
      dealYearLabel: 'Starting year',
      dealWindowLabel: 'Years either side of the center',
      revealYears: 'Reveal the year after each song (so the group can sort it)',
      sortIntro:
        'Listen, place the song on your own list, then continue. The app tells you what it was so everybody can place it.',
      sortPlaceHint: 'Write the song and year onto your paper list in sorted order.',
      sortContinue: 'Reveal and continue',
      sortLast: 'Reveal and finish',
      sortStart: 'Deal the first song',
      sortNext: 'Next song',
      sortDoneTitle: 'All songs dealt',
      sortDoneText: '{n} songs, sorted on paper. Compare your papers!',
      sortAgain: 'Deal again',
      roundCounter: 'Song {n} of {total}',
      hiddenYear: 'year hidden',
      revealSong: 'Reveal the year',
      songNumber: 'Song {n}',
      finishNow: 'Finish game',

      refineAnchor: 'I know the exact release date',
      refineAnchorHint: 'Adjust the year/month/day if you remember the real date; the “newer/older” answer is checked against it.',
      anchorYear: 'Year',
      anchorMonth: 'Month',
      anchorDay: 'Day',
      thanDate: 'than this date',
      thanYear: 'than this year',

      dbMissing: 'database file not found',
      dbNoYears: 'no songs yet',
      dbVersion: 'version',
      dbTop: 'Placements',
      dbNoCharts: 'No chart placements in this catalog',
      dbNoRanked: 'This catalog has no year-end ranks (order-only lists); any playable song is used',
      dbSongs: '{n} songs',
      dbPlayable: '{n} playable',
      dbStreamable: '{n} with preview',
      dbYears: 'years {from}–{to}',
      dbNoStream: 'No song with a preview in this range — add YouTube clips in the console',
      dbContributes: '{n} songs in the game',
      chartTop: 'Top',
      chartYearFrom: 'From year',
      chartYearTo: 'To year',
      chartAllYears: 'All years',
      periodExplain:
        'Each round shows a reference date (e.g. “1975. jún.”) or a starting song, and you guess whether the secret song is newer or older than it. The reference date can come from different places:',
      periodTitle: 'Where does the reference date come from?',
      periodRandom: "A random song's release date from the game",
      periodSameYear: 'A random year: the most common release year in the game',
      periodFloor: 'The lower year you set for the databases',
      periodPercentile: 'Uniformly random by release date (every year equally likely)',
      startExplain:
        "\"Move forward from the secret song\" is a variant of the timeline game: the anchor moves to the secret song's year after every round instead of always starting from your lower year.",
      startFloor: 'Reset to the lower year every round',
      startPeriod: 'Move forward from the secret song',
      moreSettings: 'More settings',
      chooseDb: 'Put at least one database in the game.',
      chooseChart: 'Choose at least one database.',
      chartError: 'The year range is invalid for one of the databases.',

      setupTitle: 'New game',
      setupLead:
        'One phone, everybody around it. Guess whether the next song is newer or older — then see what it was.',
      databases: 'Databases',
      databasesHint: 'Songs from the checked catalogs are merged without duplicates.',
      songs: '{n} songs · {p} playable',
      charts: 'Charts and placements',
      chartsHint:
        'A song is in the game when it placed on one of the selected lists that year, within the top N. The Year box applies to that list only.',
      yearsHint: "A song's gameplay year must fall between these years.",
      anyPlace: 'Any place',
      chartTop: 'Top',
      chartYear: 'Year',
      chartChecked: 'In the game',
      topN: 'Top {n}',
      allYears: 'Include every year of the list (ignore the year box)',
      years: 'Boundary years',
      yearFrom: 'From',
      yearTo: 'To',
      scopes: 'Music scene',
      scopeHu: 'Hungarian',
      scopeIntl: 'International',
      seedTitle: 'Starting song',
      seedHint: 'The starting song is just the first anchor; it is shown with its year.',
      seedRandom: 'Random',
      seedYear: 'From a year',
      seedYearLabel: 'Starting year',
      playbackTitle: 'Playback (the date you compare to)',
      periodTitle: 'Which date is shown?',
      periodFloor: 'Lower boundary year',
      periodSameYear: 'A random year (most common in the game)',
      periodRandom: 'A random song from the game',
      periodPercentile: 'Random by release date',
      startTitle: 'Where does playback start?',
      startFloor: 'Always from the lower boundary',
      startPeriod: 'From the shown date',
      roundsTitle: 'Rounds',
      start: 'Start game',
      pool: '{n} playable songs match · years {from}–{to}',
      poolEmpty: 'No playable songs match these filters. Widen the years or the placements.',
      poolError: 'Could not build the game: {error}',
      loadError: 'Could not load the game data: {error}',
      startError: 'Could not start the game: {error}',
      unreachable: 'Could not load the song. Check the connection and tap play again.',
      chooseDb: 'Choose at least one database.',
      chooseChart: 'Choose at least one chart or placement.',
      chooseScope: 'Choose at least one music scene.',
      yearError: 'The "From" year must not be after the "To" year.',
      rankNote: 'This list is ordered by weeks at #1, so its rows are not year-end ranks.',
      seedTag: 'Starting song',
      you: 'You',
      computer: 'Computer',
      roundOf: 'Round {n} / {total}',
      listen: 'Listen',
      listenHint: 'Tap play, then guess: is this song newer or older?',
      revealGiveUp: 'Reveal without guessing',
      playAgain: 'Play again',
      playing: 'Playing…',
      paused: 'Paused',
      ended: 'Clip finished',
      audioError: 'Playback failed — tap play to try again.',
      compareTo: 'Compare to {date}',
      newer: 'Newer',
      older: 'Older',
      newerSub: 'than the date',
      olderSub: 'than the date',
      challengeTitle: 'Date challenge',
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
      resultsTitle: 'Results',
      resultWin: 'You won {player} : {computer}!',
      resultLose: 'The computer won {computer} : {player}.',
      resultDraw: 'A draw: {player} : {computer}.',
      resultSummary: 'You {player} · Computer {computer} · {rounds} rounds',
      replay: 'Play again',
      newSetup: 'New settings',
      noRounds: 'No rounds were played.',
      yearOnly: 'year',
      yourGuess: 'Your guess: {text}',
      sideNewer: 'newer',
      sideOlder: 'older',
      sideYear: '{year}',
      gaveUp: 'You gave up',
      toastEnded: 'Game ended early',
      previousGames: 'Recent games',
      resume: 'Resume',
      consoleLink: 'Collection console',
    },
    hu: {
      editor: 'Szerkesztő',
      dbToggleHint: 'Ez a katalógus játékban',
      variantTitle: 'Játékváltozat',
      variantHint: 'Válaszd ki, hogyan játszotok. A változat saját beállításai alatta jelennek meg.',
      variantChainTitle: 'SlágerLánc',
      variantChainDesc:
        'Idővonalas lánc: minden kör mutat egy viszonyítási évet/dátumot, és kitalálod, hogy a titkos dal újabb vagy régebbi. A horgony körönként előre lép.',
      variantSortTitle: 'SlágerSor',
      variantSortDesc:
        'Egy telefon + papír, tippelés nélkül: az app lejátszik egy dalt, mindenki a saját rendezett listájára teszi. Nincs mit válaszolni, csak dalok.',
      dealModeTitle: 'Hogyan jönnek a dalok?',
      dealModeHint:
        'Mindenki papíron rendezi a dalokat; az app csak lejátssza és felfedi. Körönként egy dal, egy játékban soha nem ismétlődik.',
      dealRandom: 'Teljesen véletlen dalok',
      dealYear: 'Egy véletlen év, aztán onnan véletlen dalok',
      dealEra: 'Évenként egy dal egy véletlen központi év körül',
      dealYearLabel: 'Kezdő év',
      dealWindowLabel: 'Évek a központi év két oldalán',
      revealYears: 'Mutasd az évet minden dal után (hogy a csoport sorba tudja tenni)',
      sortIntro: 'Hallgasd meg, tedd a saját listádra, aztán lépj tovább. Az app megmondja, mi volt, hogy mindenki be tudja írni.',
      sortPlaceHint: 'Írd a dalt és az évet a papírlistádra időrendben.',
      sortContinue: 'Felfedés és tovább',
      sortLast: 'Felfedés és vége',
      sortStart: 'Az első dal kiosztása',
      sortNext: 'Következő dal',
      sortDoneTitle: 'Minden dal kiosztva',
      sortDoneText: '{n} dal, papíron rendezve. Hasonlítsátok össze!',
      sortAgain: 'Új kiosztás',
      roundCounter: '{n}. dal / {total}',
      hiddenYear: 'év elrejtve',
      revealSong: 'Év felfedése',
      songNumber: '{n}. dal',
      finishNow: 'Játék vége',

      refineAnchor: 'Tudom a pontos megjelenési dátumot',
      refineAnchorHint: 'Állítsd be az évet/hónapot/napot, ha emlékszel a valódi dátumra; az „újabb/régebbi” választ ehhez méri.',
      anchorYear: 'Év',
      anchorMonth: 'Hónap',
      anchorDay: 'Nap',
      thanDate: 'mint ez a dátum',
      thanYear: 'mint ez az év',

      dbMissing: 'az adatbázis fájl nem található',
      dbNoYears: 'még nincsenek dalok',
      dbVersion: 'verzió',
      dbTop: 'Helyezések',
      dbNoCharts: 'Ebben a katalógusban nincsenek listás helyezések',
      dbNoRanked: 'Ebben a katalógusban nincsenek év végi helyezések (csak sorrend szerinti listák); minden lejátszható dal bekerül',
      dbSongs: '{n} dal',
      dbPlayable: '{n} lejátszható',
      dbStreamable: '{n} előzetessel',
      dbYears: 'évek {from}–{to}',
      dbNoStream: 'Ebben az évtartományban nincs előzetessel rendelkező dal – adj hozzá YouTube-klipet a szerkesztőben',
      dbContributes: '{n} dal a játékban',
      chartTop: 'Top',
      chartYearFrom: 'Ettől',
      chartYearTo: 'Eddig',
      chartAllYears: 'Minden év',
      periodExplain:
        'Minden kör mutat egy viszonyítási dátumot (pl. „1975. jún.”) vagy egy kezdő dalt, és te kitalálod, hogy a titkos dal újabb vagy régebbi ennél. A viszonyítási dátum többféleképpen jöhet:',
      periodTitle: 'Honnan jön a viszonyítási dátum?',
      periodRandom: 'Egy véletlen dal megjelenési dátuma a játékból',
      periodSameYear: 'Véletlen év: a játékban leggyakoribb megjelenési év',
      periodFloor: 'Az adatbázisoknál beállított alsó év',
      periodPercentile: 'Megjelenési dátum szerint egyenletesen véletlen (minden év egyformán valószínű)',
      startExplain:
        'A „Továbblépés a titkos dalból” a szokásos idővonalas játék egyik változata: minden kör után a horgony a titkos dal évére ugrik, nem mindig az alsó évről indul.',
      startFloor: 'Minden kör az alsó évről',
      startPeriod: 'Továbblépés a titkos dalból',
      moreSettings: 'További beállítások',
      chooseDb: 'Tegyél legalább egy adatbázist a játékba.',
      chooseChart: 'Válassz legalább egy adatbázist.',
      chartError: 'Egy adatbázis évtartománya érvénytelen.',

      setupTitle: 'Új játék',
      setupLead:
        'Egy telefon, mindenki körülötte. Találd ki, hogy a következő dal újabb vagy régebbi – aztán kiderül, mi volt.',
      databases: 'Adatbázisok',
      databasesHint: 'A kipipált katalógusok dalai ismétlődések nélkül egyesülnek.',
      songs: '{n} dal · {p} lejátszható',
      charts: 'Slágerlisták és helyezések',
      chartsHint:
        'Egy dal akkor kerül a játékba, ha abban az évben a kiválasztott listák valamelyikén a top N-en belül helyezést ért el. Az „Év” mező csak az adott listára vonatkozik.',
      yearsHint: 'A dal játékéve e két év között kell legyen.',
      anyPlace: 'Bármely helyezés',
      chartTop: 'Top',
      chartYear: 'Év',
      chartChecked: 'Játékban',
      topN: 'Top {n}',
      allYears: 'A lista minden éve (az Év mezőt figyelmen kívül hagyja)',
      years: 'Határévek',
      yearFrom: 'Ettől',
      yearTo: 'Eddig',
      scopes: 'Zenei színtér',
      scopeHu: 'Magyar',
      scopeIntl: 'Nemzetközi',
      seedTitle: 'Kezdő dal',
      seedHint: 'A kezdő dal csak az első horgony; az évével együtt látszik.',
      seedRandom: 'Véletlen',
      seedYear: 'Egy évből',
      seedYearLabel: 'Kezdő év',
      playbackTitle: 'Lejátszás (a dátum, amihez hasonlítasz)',
      periodTitle: 'Melyik dátum látszik?',
      periodFloor: 'Alsó határév',
      periodSameYear: 'Véletlen év (leggyakoribb a játékban)',
      periodRandom: 'Véletlen dal a játékból',
      periodPercentile: 'Véletlen megjelenési dátum szerint',
      startTitle: 'Hol kezdődik a lejátszás?',
      startFloor: 'Mindig az alsó határtól',
      startPeriod: 'A mutatott dátumtól',
      roundsTitle: 'Körök',
      start: 'Játék indítása',
      pool: '{n} lejátszható dal felel meg · évek {from}–{to}',
      poolEmpty: 'Nincs a szűrőknek megfelelő lejátszható dal. Szélesítsd az éveket vagy a helyezéseket.',
      poolError: 'Nem sikerült felépíteni a játékot: {error}',
      loadError: 'Nem sikerült betölteni a játék adatait: {error}',
      startError: 'Nem sikerült elindítani a játékot: {error}',
      unreachable: 'Nem sikerült betölteni a dalt. Ellenőrizd a kapcsolatot, majd koppints újra a lejátszásra.',
      chooseDb: 'Válassz legalább egy adatbázist.',
      chooseChart: 'Válassz legalább egy slágerlistát vagy helyezést.',
      chooseScope: 'Válassz legalább egy zenei színteret.',
      yearError: 'Az „Ettől” év nem lehet későbbi, mint az „Eddig”.',
      rankNote: 'Ez a lista a listás időtartam szerint rendezett, ezért nem év végi helyezés.',
      seedTag: 'Kezdő dal',
      you: 'Te',
      computer: 'Gép',
      roundOf: '{n}. kör / {total}',
      listen: 'Hallgasd meg',
      listenHint: 'Koppints a lejátszásra, majd tippelj: újabb vagy régebbi ez a dal?',
      revealGiveUp: 'Felfedés tipp nélkül',
      playAgain: 'Újra',
      playing: 'Szól…',
      paused: 'Megállítva',
      ended: 'Vége',
      audioError: 'A lejátszás nem sikerült – koppints a lejátszásra újra.',
      compareTo: 'Hasonlítsd ehhez: {date}',
      newer: 'Újabb',
      older: 'Régebbi',
      newerSub: 'mint a dátum',
      olderSub: 'mint a dátum',
      challengeTitle: 'Dátum-kihívás',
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
      resultsTitle: 'Eredmények',
      resultWin: 'Megnyerted {player} : {computer} arányban!',
      resultLose: 'A gép nyert {computer} : {player} arányban.',
      resultDraw: 'Döntetlen: {player} : {computer}.',
      resultSummary: 'Te {player} · Gép {computer} · {rounds} kör',
      replay: 'Újra ugyanezt',
      newSetup: 'Új beállítások',
      noRounds: 'Nem volt kör.',
      yearOnly: 'év',
      yourGuess: 'Tipped: {text}',
      sideNewer: 'újabb',
      sideOlder: 'régebbi',
      sideYear: '{year}',
      gaveUp: 'Feladtad',
      toastEnded: 'A játék idő előtt véget ért',
      previousGames: 'Korábbi játékok',
      resume: 'Folytatás',
      consoleLink: 'Szerkesztő',
    },
  };

  const state = {
    lang: 'en',
    meta: null,
    session: null,
    audio: null,
    settings: {
      // name -> {enabled, top, from, to, sources: Set}
      databases: new Map(),
      kind: 'chain',
      seedMode: 'random',
      rounds: 10,
      period: 'random',
      start: 'floor',
      dealMode: 'random',
      revealYears: true,
    },
    pool: null,
    poolSeq: 0,
  };

  function storedLanguage() {
    try {
      return localStorage.getItem('slagersor.lang');
    } catch {
      return null;
    }
  }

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

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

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

  const MONTHS = {
    en: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
    hu: ['jan.', 'feb.', 'márc.', 'ápr.', 'máj.', 'jún.', 'júl.', 'aug.', 'szept.', 'okt.', 'nov.', 'dec.'],
  };

  function formatDate(date) {
    if (!date) return '?';
    const months = MONTHS[state.lang] || MONTHS.en;
    if (date.precision === 'day' && date.day) {
      return `${date.year}. ${months[date.month - 1]} ${date.day}.`;
    }
    if (date.precision === 'month' && date.month) {
      return `${date.year}. ${months[date.month - 1]}`;
    }
    if (date.month) return `${date.year}. ${months[date.month - 1]}`;
    return String(date.year);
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
  // Language

  function applyStaticI18n() {
    $$('[data-i18n]').forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    const langBtn = $('#lang-toggle');
    if (langBtn) {
      langBtn.textContent = state.lang === 'en' ? 'HU' : 'EN';
      langBtn.setAttribute('aria-label', state.lang === 'en' ? 'Váltás magyarra' : 'Switch to English');
    }
    const setupLink = $('a.icon-btn[href="/"]');
    if (setupLink) setupLink.title = t('editor');
  }

  function toggleLang() {
    state.lang = state.lang === 'en' ? 'hu' : 'en';
    try {
      localStorage.setItem('slagersor.lang', state.lang);
    } catch {
      /* ignore */
    }
    applyStaticI18n();
    renderDatabases();
    renderVariants();
    renderSegmented();
    renderPresets();
    if (state.session) renderSession();
    refreshPool();
  }

  // -------------------------------------------------------------------
  // Setup

  function renderSegmented() {
    const seedRow = $('#seed-mode');
    if (seedRow) {
      seedRow.querySelectorAll('button').forEach((button) => {
        button.textContent = t(button.dataset.seed === 'year' ? 'seedYear' : 'seedRandom');
        button.setAttribute('aria-pressed', String(state.settings.seedMode === button.dataset.seed));
      });
    }
    const dealRow = $('#deal-mode');
    if (dealRow) {
      dealRow.querySelectorAll('button').forEach((button) => {
        button.setAttribute('aria-pressed', String(state.settings.dealMode === button.dataset.deal));
      });
    }
    const startRow = $('#rand-start');
    if (startRow) {
      startRow.querySelectorAll('button').forEach((button) => {
        button.setAttribute('aria-pressed', String(state.settings.start === button.dataset.start));
      });
    }
    const roundsRow = $('#rounds');
    if (roundsRow) {
      roundsRow.querySelectorAll('button').forEach((button) => {
        button.setAttribute('aria-pressed', String(state.settings.rounds === Number(button.dataset.rounds)));
      });
    }
  }

  function renderPresets() {
    const period = $('#rand-period');
    if (period) {
      period.querySelectorAll('option').forEach((option) => {
        option.textContent = t(
          option.value === 'same_year'
            ? 'periodSameYear'
            : option.value === 'random_percentile'
            ? 'periodPercentile'
            : option.value === 'floor'
            ? 'periodFloor'
            : 'periodRandom'
        );
      });
      period.value = state.settings.period;
    }
  }

  const TOP_VALUES = [3, 5, 10, 20, 50];
  const VARIANTS = [
    { id: 'chain', titleKey: 'variantChainTitle', descKey: 'variantChainDesc' },
    { id: 'sort', titleKey: 'variantSortTitle', descKey: 'variantSortDesc' },
  ];

  function renderVariants() {
    const box = $('#variant-list');
    if (!box) return;
    box.innerHTML = VARIANTS.map(
      (variant) => `<button type="button" class="variant-card${
        state.settings.kind === variant.id ? ' selected' : ''
      }" data-variant="${variant.id}" role="radio" aria-checked="${state.settings.kind === variant.id}">
        <strong>${esc(t(variant.titleKey))}</strong>
        <span>${esc(t(variant.descKey))}</span>
      </button>`
    ).join('');
    const chain = $('#chain-settings');
    const sort = $('#sort-settings');
    if (chain) chain.hidden = state.settings.kind !== 'chain';
    if (sort) sort.hidden = state.settings.kind !== 'sort';
    const dealYear = $('#deal-year-field');
    if (dealYear) dealYear.hidden = state.settings.dealMode !== 'year';
    const dealWindow = $('#deal-window-field');
    if (dealWindow) dealWindow.hidden = state.settings.dealMode !== 'era';
  }

  function databaseLabel(item) {
    const meta = state.meta?.source_labels || {};
    const labels = (item.overview?.sources || [])
      .map((source) => meta[source.source]?.label_en || source.source)
      .filter(Boolean);
    const name = item.name;
    if (name === 'slagersor') return state.lang === 'hu' ? 'Saját katalógus' : 'Own catalog';
    if (labels.length) {
      const label = labels[0].replace(/\s*\((?:19|20)\d\d[^)]*\)\s*/g, ' ').trim();
      return label.length > 44 ? `${label.slice(0, 42)}…` : label;
    }
    return name;
  }

  function databaseTitle(item) {
    const meta = state.meta?.source_labels || {};
    const labels = (item.overview?.sources || []).map(
      (source) => meta[source.source]?.[state.lang === 'hu' ? 'label_hu' : 'label_en'] || source.source
    );
    return labels.length ? labels.join(' · ') : databaseLabel(item);
  }

  function databaseSetting(item) {
    if (!state.settings.databases.has(item.name)) {
      const overview = item.overview || {};
      state.settings.databases.set(item.name, {
        enabled: false,
        top: 10,
        from: overview.playable_year_from ?? overview.year_from ?? 1960,
        to: overview.playable_year_to ?? overview.year_to ?? 2026,
        sources: new Set(),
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
          overview.streamable_count !== undefined && overview.streamable_count !== overview.playable_count
            ? t('dbStreamable', { n: overview.streamable_count })
            : '',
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
          `<option value="0">${esc(t('anyPlace'))}</option>`,
          ...TOP_VALUES.map((value) => `<option value="${value}">${esc(t('topN', { n: value }))}</option>`),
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
    // Reflect the current Top/range values (rendered HTML has no "selected").
    for (const item of items) {
      const card = box.querySelector(`[data-db-card="${CSS.escape(item.name)}"]`);
      const setting = state.settings.databases.get(item.name);
      if (!card || !setting) continue;
      const top = card.querySelector('[data-db-top]');
      if (top) top.value = String(setting.top);
    }
  }

  function collectedChartFilters() {
    const charts = [];
    const chartYears = {};
    for (const [name, setting] of state.settings.databases.entries()) {
      if (!setting.enabled) continue;
      const from = Number(setting.from);
      const to = Number(setting.to);
      if (!Number.isFinite(from) || !Number.isFinite(to) || from > to) continue;
      const item = state.meta.databases.find((entry) => entry.name === name);
      const ranked = ((item?.overview?.sources) || []).filter(
        (source) => !(state.meta.source_labels?.[source.source]?.ranked_only)
      );
      const chosen = ranked.filter((source) => setting.sources.has(source.source));
      if (chosen.length) {
        for (const source of chosen) {
          charts.push({ source: source.source, top: setting.top });
          chartYears[source.source] = [from, to];
        }
      } else {
        charts.push({ source: null, top: setting.top });
      }
    }
    return { charts, chartYears };
  }

  function buildSetupBody() {
    const scopes = [];
    if ($('#scope-hu')?.checked) scopes.push('hu');
    if ($('#scope-intl')?.checked) scopes.push('intl');
    const { charts, chartYears } = collectedChartFilters();
    const enabled = [...state.settings.databases.entries()].filter(([, setting]) => setting.enabled);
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
    // chart_years: {source: [from, to]}
    const chartYearRanges = {};
    for (const [source, range] of Object.entries(chartYears)) {
      if (Array.isArray(range) && range.length === 2) {
        chartYearRanges[source] = { from: range[0], to: range[1] };
      }
    }
    return {
      kind: state.settings.kind,
      deal_mode: state.settings.dealMode,
      deal_year: Number($('#deal-year')?.value || 1975),
      deal_window: Number($('#deal-window')?.value || 3),
      reveal_years: $('#reveal-years')?.checked ?? true,
      databases: enabled.map(([name]) => name),
      year_from: from ?? 1960,
      year_to: to ?? 2026,
      database_years: databaseYears,
      scopes,
      charts,
      chart_year_ranges: chartYearRanges,
      rounds: state.settings.rounds,
      seed_mode: state.settings.seedMode,
      seed_year: Number($('#seed-year')?.value || 1975),
      rand_period: state.settings.period,
      rand_start: state.settings.start,
    };
  }

  let poolTimer = null;

  function refreshPool() {
    if (poolTimer) window.clearTimeout(poolTimer);
    poolTimer = window.setTimeout(loadPool, 260);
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

  async function startGame(event) {
    event.preventDefault();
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
      try {
        localStorage.setItem('slagersor.game', session.id);
      } catch {
        /* ignore */
      }
      goGame();
    } catch (error) {
      toast(t('startError', { error: error.message }), 'error');
      showSetupError(t('startError', { error: error.message }));
    } finally {
      if (startBtn) startBtn.disabled = false;
      refreshPool();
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
  // Session rendering

  function showScreen(name) {
    for (const screen of ['setup', 'game', 'results']) {
      const el = $(`#${screen}`);
      if (el) el.hidden = screen !== name;
    }
  }

  function goGame() {
    showScreen('game');
    renderSession();
  }

  function goSetup() {
    showScreen('setup');
    state.session = null;
    try {
      localStorage.removeItem('slagersor.game');
    } catch {
      /* ignore */
    }
    refreshPool();
  }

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
    if (fill) {
      const done = session.rounds.length;
      fill.style.width = `${Math.min(100, (done / session.rounds_total) * 100)}%`;
    }
    const seedCard = $('#seed-card');
    if (seedCard) {
      const seed = session.seed;
      seedCard.hidden = !seed;
      if (seed) {
        $('#seed-title').textContent = seed.title;
        $('#seed-artist').textContent = seed.artist;
        $('#seed-year').textContent = formatYear(seed.date) + (seed.date && seed.date.month ? ` · ${formatDate(seed.date)}` : '');
      }
    }
    const slot = $('#round-slot');
    const actions = $('#actions');
    if (!slot || !actions) return;
    if (!session.rounds.length && !session.active_round) {
      // First launch: ask for the first round (the seed already anchors it).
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
      actions.innerHTML = `<button class="btn primary big" id="sort-first" type="button">${esc(t('sortStart'))} ▶</button>`;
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
      $('#sort-reveal')?.addEventListener('click', () => revealSortRound());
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
      </div>`;
    }
    const hasMore = session.rounds.length < session.rounds_total;
    actions.innerHTML = `<button class="btn primary big" id="sort-next" type="button">${esc(
      hasMore ? t('sortNext') : t('finishNow')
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
      renderSortSession();
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
    }
  }

  function renderActiveRound(round) {
    const slot = $('#round-slot');
    const actions = $('#actions');
    const challenge = round.verse_challenge;
    const defaultLabel = formatDate(round.default_date);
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
              <select id="anchor-month">${MONTHS[state.lang]
                .map(
                  (name, index) =>
                    `<option value="${index + 1}"${
                      round.default_date?.month === index + 1 ? ' selected' : ''
                    }>${esc(name)}</option>`
                )
                .join('')}</select>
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
      $('#guess-year')?.addEventListener('click', () => submitYearGuess());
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
    // Auto-load the clip (a user gesture may still be required to hear it).
    playToken(round.token, false);
  }

  function setGuessEnabled(enabled) {
    $$('.guess-btn').forEach((button) => {
      button.disabled = !enabled;
    });
    const yearBtn = $('#guess-year');
    if (yearBtn) yearBtn.disabled = !enabled;
  }

  function renderRevealed(round) {
    const slot = $('#round-slot');
    const actions = $('#actions');
    if (!round) {
      slot.innerHTML = '';
      actions.innerHTML = '';
      return;
    }
    const song = round.song;
    const badge = round.correct ? 'correct' : 'wrong';
    const badgeText = round.correct ? t('correct') : round.guess && round.guess.reason === 'gave_up' ? t('revealed') : t('wrong');
    slot.innerHTML = `<div class="reveal-card">
      <span class="reveal-badge ${badge}">${esc(badgeText)}</span>
      <span class="song-title">${esc(song.title)}</span>
      <span class="song-artist">${esc(song.artist)}</span>
      <span class="song-year">${esc(formatYear(song.date))}</span>
      <span class="song-date">${esc(formatDate(song.date))}</span>
      <span class="reveal-compare">${esc(
        t('yourGuess', { text: guessText(round) })
      )}</span>
    </div>`;
    const hasMore = state.session.rounds.length < state.session.rounds_total;
    actions.innerHTML = `<button class="btn primary big" id="next-round" type="button">${esc(
      hasMore ? t('nextRound') : t('seeResults')
    )}</button>`;
    $('#next-round')?.addEventListener('click', () => nextRound());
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
    const rounds = session.rounds.length;
    if (session.kind === 'sort') {
      if (hero) hero.textContent = t('sortDoneText', { n: rounds });
    } else if (hero) {
      const result =
        session.result === 'player'
          ? t('resultWin', { player: session.player_score, computer: session.computer_score })
          : session.result === 'computer'
          ? t('resultLose', { player: session.player_score, computer: session.computer_score })
          : t('resultDraw', { player: session.player_score, computer: session.computer_score });
      hero.textContent = `${result}`;
    }
    const list = $('#result-list');
    if (list) {
      if (!rounds) {
        list.innerHTML = `<li><span class="num">·</span><span>${esc(t('noRounds'))}</span></li>`;
      } else {
        list.innerHTML = session.rounds
          .map((round) => {
            const hideYear = session.kind === 'sort' && session.config && session.config.reveal_years === false;
            return `<li>
              <span class="num">${round.number}</span>
              <span class="res-title">${esc(round.song.title)}</span>
              <span class="res-artist">${esc(round.song.artist)}</span>
              <span class="res-year ${session.kind === 'sort' ? '' : round.correct ? 'res-ok' : 'res-x'}">${esc(
                hideYear ? '—' : formatYear(round.song.date)
              )}</span>
            </li>`;
          })
          .join('');
      }
    }
  }

  // -------------------------------------------------------------------
  // Audio

  let playingToken = null;

  async function playToken(token, userGesture) {
    const audio = state.audio;
    if (!audio) return;
    setAudioState(t('playing'));
    try {
      const result = await api(`/api/game/preview/${encodeURIComponent(token)}`);
      if (!result.preview_url) throw new Error(t('unreachable'));
      try {
        // Assigning src always resets playback, so a replay starts from the top.
        audio.src = result.preview_url;
        playingToken = token;
        audio.load();
      } catch {
        /* ignore */
      }
      if (userGesture) {
        await audio.play();
      } else {
        await audio.play().catch(() => setAudioState(t('paused')));
      }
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
      const session = first ? await post(`/api/game/sessions/${state.session.id}/round`) : await nextRound();
      state.session = session;
      state.lastRoundNumber = null;
      renderSession();
      const token = session.active_round?.token;
      if (token) playToken(token, true);
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
    }
  }

  async function nextRound() {
    if (!state.session) return;
    try {
      state.session = await post(`/api/game/sessions/${state.session.id}/round`);
      state.lastRoundNumber = null;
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
      state.lastRoundNumber = null;
      if (result.game.status === 'finished') {
        renderResults();
        return;
      }
      renderSession();
      if (!result.correct) setGuessEnabled(false);
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
      setGuessEnabled(true);
    }
  }

  async function giveUp() {
    if (!state.session) return;
    try {
      const result = await api(`/api/game/sessions/${state.session.id}/reveal`, { method: 'POST', body: {} });
      state.session = result.game;
      if (result.game.status === 'finished') {
        renderResults();
        return;
      }
      renderSession();
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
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
      if (result.game.status === 'finished') {
        renderResults();
        return;
      }
      renderSession();
    } catch (error) {
      toast(t('guessError', { error: error.message }), 'error');
      setGuessEnabled(true);
    }
  }

  async function endGame() {
    if (!state.session) return;
    if (!window.confirm(t('toastEnded') + '?')) return;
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
      state.lastRoundNumber = null;
      goGame();
    } catch (error) {
      toast(t('startError', { error: error.message }), 'error');
    }
  }

  // -------------------------------------------------------------------
  // Setup event wiring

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
    $('#setup-form')?.addEventListener('submit', startGame);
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
        const ranked = ((item?.overview?.sources) || []).filter(
          (source) => !(state.meta.source_labels?.[source.source]?.ranked_only)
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
      refreshPool();
    });
    $('#db-list')?.addEventListener('input', (event) => {
      const card = event.target.closest('[data-db-card]');
      if (!card) return;
      const setting = state.settings.databases.get(card.dataset.dbCard);
      if (!setting) return;
      if (event.target.matches('[data-db-from]')) setting.from = event.target.value.trim();
      else if (event.target.matches('[data-db-to]')) setting.to = event.target.value.trim();
      else return;
      refreshPool();
    });

    $('#variant-list')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-variant]');
      if (!button) return;
      state.settings.kind = button.dataset.variant;
      renderVariants();
      renderSegmented();
      refreshPool();
    });
    $('#deal-mode')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-deal]');
      if (!button) return;
      state.settings.dealMode = button.dataset.deal;
      renderVariants();
      renderSegmented();
      refreshPool();
    });
    $('#reveal-years')?.addEventListener('change', (event) => {
      state.settings.revealYears = event.target.checked;
    });
    for (const id of ['#deal-year', '#deal-window']) {
      $(id)?.addEventListener('input', refreshPool);
    }
    $('#rounds')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-rounds]');
      if (!button) return;
      state.settings.rounds = Number(button.dataset.rounds);
      renderSegmented();
      refreshPool();
    });

    $('#seed-mode')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-seed]');
      if (!button) return;
      state.settings.seedMode = button.dataset.seed;
      const field = $('#seed-year-field');
      if (field) field.hidden = state.settings.seedMode !== 'year';
      renderSegmented();
      refreshPool();
    });

    $('#rand-period')?.addEventListener('change', (event) => {
      state.settings.period = event.target.value;
    });
    $('#rand-start')?.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-start]');
      if (!button) return;
      state.settings.start = button.dataset.start;
      renderSegmented();
    });
    $('#seed-year')?.addEventListener('input', refreshPool);
    for (const id of ['#scope-hu', '#scope-intl']) {
      $(id)?.addEventListener('change', refreshPool);
    }
  }

  // -------------------------------------------------------------------
  // Boot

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
    renderPresets();
    refreshPool();
  }

  async function resumeGame() {
    let id = null;
    try {
      id = localStorage.getItem('slagersor.game');
    } catch {
      id = null;
    }
    if (!id) return;
    try {
      const session = await api(`/api/game/sessions/${encodeURIComponent(id)}`);
      if (session.status === 'finished') return;
      state.session = session;
      goGame();
    } catch {
      try {
        localStorage.removeItem('slagersor.game');
      } catch {
        /* ignore */
      }
    }
  }

  async function init() {
    const saved = storedLanguage();
    if (saved === 'hu' || saved === 'en') state.lang = saved;
    applyStaticI18n();
    bindEvents();
    await loadMeta();
    await resumeGame();
    if (!state.session) {
      showScreen('setup');
      refreshPool();
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
