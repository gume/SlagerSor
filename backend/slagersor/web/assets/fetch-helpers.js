/* Shared fetch helpers for the console, the scrape page and the game. */
(() => {
  'use strict';

  async function api(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(options.headers || {}),
      },
    });
    const contentType = response.headers.get('content-type') || '';
    const text = await response.text();
    let data = text;
    if (contentType.includes('application/json')) {
      try {
        data = text ? JSON.parse(text) : null;
      } catch (error) {
        if (response.ok) throw new Error(`Invalid JSON response: ${error.message}`);
        data = text;
      }
    }
    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      if (data && typeof data === 'object' && data.detail) {
        message =
          typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      } else if (typeof data === 'string' && data.trim()) {
        message = data.trim().slice(0, 300);
      }
      throw new Error(message);
    }
    return data;
  }

  const postJson = (path, body = {}) =>
    api(path, { method: 'POST', body: JSON.stringify(body) });
  const patchJson = (path, body) =>
    api(path, { method: 'PATCH', body: JSON.stringify(body) });

  // Static tooltips: a short, plain description of what each control does.
  const TIPS = {
    en: {
      'table-import-dry': 'Show what the import would change, without saving.',
      'db-import-overwrite': 'Replace an existing database with the uploaded file.',
      'db-import-activate': 'Make the uploaded database the selected one.',
      'enrich-wikidata': 'Also cross-check the linked Wikidata items.',
      'enrich-discogs': 'Also cross-check the Discogs release year.',
      'links-missing-year-deezer': 'Only retry songs that have no year yet.',
      'links-missing-year-musicbrainz': 'Only retry songs that have no year yet.',
      'links-missing-year-discogs': 'Only retry songs that have no year yet.',
      'db-manage-toggle': 'Show/hide the database panel: choose, create, rename, export, import or delete catalogs.',
      'refresh-all': 'Reload the catalog, statistics, link checks and jobs.',
      'lang-toggle': 'Switch the interface between English and Hungarian.',
      'db-select': 'Switch to another catalog database.',
      'db-create-btn': 'Create the named SQLite catalog and select it.',
      'db-export-btn': 'Download the selected database as a whole .db file.',
      'db-import-btn': 'Upload a .db file as a new (or replaced) catalog.',
      'table-export-csv': 'Download the songs as a CSV table (title, date, year, status, charts) to edit outside the console.',
      'table-export-json': 'Download the songs as JSON, the same fields as the CSV export.',
      'table-import-btn': 'Apply an edited CSV/JSON export back: changed cells are written, empty cells are left alone.',
      'clips-scan-btn': 'List songs whose stored YouTube clip has no audio file on the server.',
      'clips-redownload-btn': 'Re-download the missing clips from their stored video ids and offsets.',
      'presets': 'Run a curated Deezer playlist preset.',
      'disc-submit': 'Start the Deezer search and add the found songs to the selected database.',
      'disc-reset': 'Clear the discovery form.',
      'disc-mode': 'What to search for: tracks, an artist’s top tracks, or a playlist.',
      'disc-refresh': 'Ignore cached Deezer responses and query the API again.',
      'jobs-max-parallel': 'How many background jobs may run at the same time (rate limits stay shared).',
      'filters-reset': 'Clear every catalog filter.',
      'page-prev': 'Previous page of the catalog.',
      'page-next': 'Next page of the catalog.',
      'global-sync-btn': 'Copy the selected database’s songs into the shared global song database.',
      'global-check-btn': 'Compare the selected database with the global song database (duplicates, missing songs).',
      'enrich-start': 'Look up MusicBrainz (and optionally Wikidata/Discogs) in the background.',
      'verify-btn': 'Recompute each song’s year and status from the evidence already collected.',
      'bulk-scope-apply': 'Set the scope (Hungarian / international) of the selected songs.',
      'bulk-genre-add': 'Add the chosen genre to the selected songs.',
      'bulk-genre-remove': 'Remove the chosen genre from the selected songs.',
      'bulk-activate': 'Keep the selected songs in play.',
      'bulk-deactivate': 'Archive the selected songs (remove them from play).',
      'bulk-enrich': 'Look up the selected songs in MusicBrainz/Discogs in the background.',
      'bulk-identify': 'Identify the selected songs (Discogs → LLM) and apply the found years.',
      'bulk-check-audio': 'Check whether the Deezer previews of the selected songs still play.',
      'bulk-clear': 'Clear the selection.',
      'select-page': 'Select/deselect every song on this page.',
      'f-preview': 'Filter by preview source: Deezer preview, local audio clip, or none.',
      'f-link': 'Filter by which source (Deezer/MusicBrainz/Discogs) the song is linked to.',
      'f-locked': 'Filter by manually locked years.',
      'f-chart-year': 'Only songs with a chart placement in this year.',
      'f-chart-top': 'Only songs whose best chart placement is within the top N.',
      'f-sort': 'Change the catalog order.',
      'f-per-page': 'How many songs are listed per page.',
      'clip-play-btn': 'Play the recorded audio clip.',
      'clip-delete-btn': 'Delete the recorded audio clip of this song.',
      'clip-search-btn': 'Search YouTube for candidate videos without building a clip.',
      'clip-build-btn': 'Download the chosen video and cut a ~30 s clip.',
      'identify-btn': 'Identify the song (Discogs → LLM); a found year is applied and locked.',
      'identify-youtube-btn': 'Identify the song and also find a YouTube video for the clip.',
      'mb-repair-btn': 'Search MusicBrainz for this song with fallback spellings and store the recording.',
      'mb-enrich-btn': 'Queue a fresh MusicBrainz check for this song (see Background jobs).',
      'discogs-repair-btn': 'Look up this song’s Discogs release.',
      'discogs-enrich-btn': 'Queue a fresh Discogs cross-check for this song.',
      'ss-save': 'Store the cited external source as evidence for this song.',
      'unlock-btn': 'Unlock the manual year so automatic verification can recompute it.',
      'save-override': 'Save the year and lock it as a manual decision.',
      'modal-play': 'Play the song in the console player.',
      'modal-play-deezer': 'Play the Deezer preview of this song.',
      'modal-refresh-preview': 'Fetch a fresh Deezer preview URL (they expire).',
      'modal-check-preview': 'Check whether the Deezer preview still plays.',
      'modal-close': 'Close the song dialog.',
      'player-toggle': 'Play/pause the current song.',
      'player-close': 'Close the player.',
      'player-refresh': 'Refresh the Deezer preview URL and retry playback.',
      'player-deezer': 'Open the song on Deezer.',
      'linkRescan': 'Recount linked/missing songs without searching again.',
      'linkRepair': 'Try to link the next missing songs right now and report the result.',
      'linkRepairAll': 'Queue a background job that retries every song missing this link.',
    },
    hu: {
      'table-import-dry': 'Megmutatja, mit változtatna az import, mentés nélkül.',
      'db-import-overwrite': 'A feltöltött fájllal lecseréli a meglévő adatbázist.',
      'db-import-activate': 'A feltöltött adatbázis legyen a kiválasztott.',
      'enrich-wikidata': 'A kapcsolt Wikidata-elemek egyeztetése is.',
      'enrich-discogs': 'A Discogs kiadási év egyeztetése is.',
      'links-missing-year-deezer': 'Csak az év nélküli dalok újrapróbálása.',
      'links-missing-year-musicbrainz': 'Csak az év nélküli dalok újrapróbálása.',
      'links-missing-year-discogs': 'Csak az év nélküli dalok újrapróbálása.',
      'db-manage-toggle': 'Adatbázis-panel megjelenítése/elrejtése: katalógus választása, létrehozása, átnevezése, exportja, importja, törlése.',
      'refresh-all': 'Katalógus, statisztikák, link-ellenőrzések és feladatok újratöltése.',
      'lang-toggle': 'Az felület nyelve váltása angol és magyar között.',
      'db-select': 'Váltás másik katalógus-adatbázisra.',
      'db-create-btn': 'A megadott nevű SQLite-katalógus létrehozása és kiválasztása.',
      'db-export-btn': 'A kiválasztott adatbázis letöltése egy teljes .db fájlként.',
      'db-import-btn': '.db fájl feltöltése új (vagy lecserélendő) katalógusként.',
      'table-export-csv': 'A dalok CSV táblázatként (cím, dátum, év, státusz, listák) a konzolon kívüli szerkesztéshez.',
      'table-export-json': 'A dalok JSON-ban, ugyanazokkal a mezőkkel, mint a CSV export.',
      'table-import-btn': 'A szerkesztett CSV/JSON export visszaírása: a módosított cellák bekerülnek, az üresek nem.',
      'clips-scan-btn': 'Listázza, mely daloknál nincs meg a tárolt YouTube-klip hangfájlja.',
      'clips-redownload-btn': 'A hiányzó klipek újraletöltése a tárolt videó id és kezdés alapján.',
      'presets': 'Egy válogatott Deezer-lejátszási lista sablon futtatása.',
      'disc-submit': 'Deezer-keresés indítása, a talált dalok a kiválasztott adatbázisba kerülnek.',
      'disc-reset': 'A gyűjtő űrlap törlése.',
      'disc-mode': 'Mit keresünk: dalokat, egy előadó legjobb dalait vagy egy lejátszási listát.',
      'disc-refresh': 'A gyorsítótár megkerülése, új Deezer-lekérdezés.',
      'jobs-max-parallel': 'Hány háttérfeladat fusson egyszerre (a sebességkorlátok közösek maradnak).',
      'filters-reset': 'Minden katalógus-szűrő törlése.',
      'page-prev': 'Előző oldal a katalógusban.',
      'page-next': 'Következő oldal a katalógusban.',
      'global-sync-btn': 'A kiválasztott adatbázis dalainak átmásolása a közös globális daladatbázisba.',
      'global-check-btn': 'A kiválasztott adatbázis összevetése a globális daladatbázissal (ismétlődések, hiányzó dalok).',
      'enrich-start': 'MusicBrainz (és opcionálisan Wikidata/Discogs) lekérdezése a háttérben.',
      'verify-btn': 'A dalok évének és státuszának újraszámítása a már összegyűjtött bizonyítékokból.',
      'bulk-scope-apply': 'A kijelölt dalok hatókörének beállítása (magyar / nemzetközi).',
      'bulk-genre-add': 'A kiválasztott műfaj hozzáadása a kijelölt dalokhoz.',
      'bulk-genre-remove': 'A kiválasztott műfaj eltávolítása a kijelölt dalokból.',
      'bulk-activate': 'A kijelölt dalok játékban tartása.',
      'bulk-deactivate': 'A kijelölt dalok archiválása (kivétel a játékból).',
      'bulk-enrich': 'A kijelölt dalok MusicBrainz/Discogs ellenőrzése a háttérben.',
      'bulk-identify': 'A kijelölt dalok azonosítása (Discogs → LLM) és a talált év alkalmazása.',
      'bulk-check-audio': 'A kijelölt dalok Deezer-előzeteseinek ellenőrzése.',
      'bulk-clear': 'A kijelölés törlése.',
      'select-page': 'Az oldal összes dalának kijelölése/törlése.',
      'f-preview': 'Szűrés előzetes-forrás szerint: Deezer-előzetes, helyi hangklip vagy nincs.',
      'f-link': 'Szűrés, mely forráshoz (Deezer/MusicBrainz/Discogs) van kapcsolva a dal.',
      'f-locked': 'Szűrés kézzel zárolt évek szerint.',
      'f-chart-year': 'Csak azok a dalok, amelyeknek ebben az évben van slágerlista-helyezése.',
      'f-chart-top': 'Csak azok a dalok, amelyek legjobb helyezése az első N-be esik.',
      'f-sort': 'A katalógus sorrendjének módosítása.',
      'f-per-page': 'Hány dal legyen egy oldalon.',
      'clip-play-btn': 'A rögzített hangklip lejátszása.',
      'clip-delete-btn': 'A dal rögzített hangklipjének törlése.',
      'clip-search-btn': 'YouTube-jelöltek keresése klip nélkül.',
      'clip-build-btn': 'A kiválasztott videó letöltése és kb. 30 mp-es klip vágása.',
      'identify-btn': 'A dal azonosítása (Discogs → LLM); a talált év beállítva és zárolva.',
      'identify-youtube-btn': 'Azonosítás és YouTube-videó keresése is a kliphez.',
      'mb-repair-btn': 'MusicBrainz-keresés tartalék írásmódokkal, a felvétel eltárolása.',
      'mb-enrich-btn': 'Új MusicBrainz-ellenőrzés sorba állítása a dalhoz (Háttérfeladatok).',
      'discogs-repair-btn': 'A dal Discogs-kiadásának megkeresése.',
      'discogs-enrich-btn': 'Új Discogs-egyeztetés sorba állítása a dalhoz.',
      'ss-save': 'A megadott külső forrás bizonyítékként tárolása a dalhoz.',
      'unlock-btn': 'A kézi év zárolásának feloldása, hogy az automatikus ellenőrzés újraszámolhassa.',
      'save-override': 'Az év mentése és kézi döntésként zárolása.',
      'modal-play': 'A dal lejátszása a konzol lejátszójában.',
      'modal-play-deezer': 'A dal Deezer-előzetesének lejátszása.',
      'modal-refresh-preview': 'Új Deezer-előzetes link lekérése (a régi lejár).',
      'modal-check-preview': 'A Deezer-előzetes lejátszhatóságának ellenőrzése.',
      'modal-close': 'A dal párbeszédablak bezárása.',
      'player-toggle': 'Az aktuális dal lejátszása/szüneteltetése.',
      'player-close': 'A lejátszó bezárása.',
      'player-refresh': 'Az előzetes link frissítése és az újrapróbálás.',
      'player-deezer': 'A dal megnyitása a Deezeren.',
      'linkRescan': 'Kapcsolt/hiányzó dalok újraszámolása újrakeresés nélkül.',
      'linkRepair': 'A következő hiányzó linkű dalok javítása most, az eredmény kiírásával.',
      'linkRepairAll': 'Háttérfeladat indítása, amely minden hiányzó linkű dalt újrapróbál.',
    },
  };

  function tipText(id) {
    if (!id) return '';
    const dicts = TIPS;
    const lang = document.documentElement.lang === 'hu' ? 'hu' : 'en';
    const value = (dicts[lang] || {})[id] || (dicts.en || {})[id] || '';
    return value;
  }

  window.SlS = Object.assign(window.SlS || {}, { api, postJson, patchJson, tipText });
})();
