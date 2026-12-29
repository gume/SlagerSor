/* SlágerSor scrape page — Deezer discovery into the selected database. */
(() => {
  'use strict';

  const I18N = {
    en: {
      brandSub: 'Collection console',
      tagline: 'Discover, verify and organize songs that stream straight from Deezer.',
      scrapeNav: '⌕ Scrape',
      backToConsole: '← Console',
      scrapeSub: 'Chart scraping',
      scrapeTagline: 'Collect songs from Deezer into the selected catalog database.',
      scrapeHint: 'Everything collected here lands in the selected database.',
      scrapeFooter: 'SlágerSor · chart scraping · imports go to the selected SQLite database',
      database: 'Database',
      playGame: 'Play',
      deezerGaps: 'Find missing Deezer links',
      deezerGapHint:
        'Retry the Deezer search for songs of the active database that have no Deezer track (chart imports may have failed earlier).',
      deezerGapScan: 'Scan',
      deezerGapRun: 'Repair in background',
      deezerGapResult: '{missing} songs without Deezer ({checked} already tried) · {repaired} repaired',
      deezerGapQueued: 'Deezer gap repair queued',
      deezerGapFailed: 'Gap repair failed: {error}',
      jobDeezerGaps: 'Deezer gap repair',
      jobGlobalSync: 'Global song database sync',
      dbRename: 'Rename',
      anyRankType: 'Not set',
      statLocalPreview: 'Local clip',
      databaseSwitched: 'Switched database: {name}',
      databaseSwitchFailed: 'Could not switch database: {error}',
      refresh: 'Refresh',
      collectTitle: 'Collect from Deezer',
      collectHint:
        'Keyless public search. 30-second previews always stream from Deezer — no offline packs needed.',
      presets: 'Curated presets',
      noPresets: 'No presets available.',
      presetRun: 'Run preset',
      presetQueries: '{n} playlist queries',
      mode: 'Search type',
      modeTracks: 'Track search',
      modeArtist: 'Artist / band top tracks',
      modePlaylist: 'Playlist name',
      modePlaylistId: 'Playlist ID or URL',
      query: 'Search text',
      artist: 'Artist / band',
      track: 'Track title keywords',
      playlist: 'Playlist name',
      playlistId: 'Deezer playlist ID or URL',
      limit: 'Track limit',
      maxPlaylists: 'Playlists to import',
      genres: 'Genres for new songs',
      bypassCache: 'Bypass HTTP cache',
      startDiscovery: 'Start discovery',
      clearForm: 'Clear',
      hideLog: 'Hide log',
      showLog: 'Show log',
      verifyTitle: 'Recompute year status',
      verifyHint:
        'MusicBrainz is the primary source; Wikidata cross-checks linked MBIDs. Manual year locks are never overwritten.',
      scopeFilter: 'Scope',
      allScopes: 'All scopes',
      wikidataCheck: 'Cross-check Wikidata',
      discogsCheck: 'Cross-check Discogs (needs DISCOGS_PAT, free token)',
      enrichBtn: 'Enrich songs',
      verifyBtn: 'Recompute statuses now',
      verifyScope: 'Songs',
      verifyScopeAll: 'All songs (default)',
      verifyScopeOpen: 'Only undecided / disputed',
      verifyScopeLocked: 'Only locked years',
      enrichTitle: 'Fetch music metadata now (Deezer, MusicBrainz, Discogs)',
      enrichHint:
        'Optional and slow: looks up and stores missing evidence for the chosen songs (rate limited, runs in the background). The missing-link sections above are usually the better first step.',
      verifyTiming:
        'MusicBrainz allows ~1 request per second, so enrichment runs in the background.',
      jobsTitle: 'Background jobs',
      noJobs: 'No jobs yet in this session.',
      catalogTitle: 'Song catalog',
      searchLabel: 'Search catalog',
      status: 'Status',
      anyStatus: 'Any status',
      preview: 'Preview',
      chartFilters: 'Chart rankings',
      chartSource: 'Chart / list',
      chartAnySource: 'Any chart / list',
      chartGroupScraped: 'Scraped charts (slagerlistak, Táncdalfesztivál)',
      chartGroupLocal: 'Local lists (Billboard, DE, UK, HU)',
      chartYear: 'Chart year',
      chartAnyYear: 'Any year',
      chartTop: 'Top placement',
      chartAnyRank: 'Any placement',
      chartTop5: 'Top 5',
      chartTop10: 'Top 10',
      chartTop20: 'Top 20',
      chartTop50: 'Top 50',
      thChart: 'Chart',
      chartNoRank: 'unranked',
      chartDuration: 'order #{n}',
      chartBest: '#{rank}',
      chartYearsLabel: 'Chart years: {years}',
      chartFilterHint: 'e.g. Billboard from 1975, top 5',
      anyPreview: 'Any preview state',
      withPreview: 'Has preview (Deezer or local)',
      noPreview: 'No preview',
      playable: 'Playable',
      anyPlayable: 'Playable or not',
      playableOnly: 'Playable only',
      nonPlayable: 'Not playable',
      active: 'Active',
      anyActive: 'Active + archived',
      activeOnly: 'Active',
      inactiveOnly: 'Inactive',
      locked: 'Locked',
      anyLock: 'Any lock state',
      lockedOnly: 'Locked',
      unlockedOnly: 'Unlocked',
      sort: 'Sort',
      sortIdAsc: 'Newest last',
      sortIdDesc: 'Newest first',
      sortYearAsc: 'Year ↑',
      sortYearDesc: 'Year ↓',
      sortArtist: 'Artist A–Z',
      sortTitle: 'Title A–Z',
      sortChartYearAsc: 'Gameplay year ↑ (by title)',
      sortChartYearDesc: 'Gameplay year ↓ (by title)',
      sortStatus: 'Status',
      sortUpdated: 'Recently changed',
      perPage: 'Per page',
      reset: 'Reset',
      scope: 'Scope',
      anyScope: 'Any scope',
      genresFilter: 'Genres',
      anyGenre: 'Any genre',
      setScope: 'Set scope',
      addGenre: '+ Genre',
      removeGenre: '− Genre',
      activate: 'Activate',
      deactivate: 'Deactivate',
      enrichSelected: 'Enrich selected',
      checkSelected: 'Check previews',
      clearSelection: 'Clear',
      thSong: 'Song',
      thYear: 'Year',
      thStatus: 'Status',
      thGenres: 'Genres',
      thScope: 'Scope',
      thPreview: 'Preview',
      thActions: 'Actions',
      noSongs: 'No songs match these filters.',
      noSongsHint:
        'Import the legacy list from the CLI, run a preset above, or widen the filters.',
      loading: 'Loading…',
      prev: '← Previous',
      next: 'Next →',
      footerNote:
        'SlágerSor collection console · SQLite catalog · Audio previews stream from Deezer',
      nowPlaying: 'Now playing',
      phQuery: 'e.g. Bohemian Rhapsody',
      phArtist: 'e.g. Queen',
      phTrack: 'e.g. Bohemian Rhapsody',
      phPlaylist: 'e.g. magyar 80-as évek slágerek',
      phPlaylistId: 'https://www.deezer.com/playlist/123456789',
      phFilter: 'Search title, artist, album…',
      statTotal: 'Total songs',
      statPlayable: 'Playable',
      statVerified: 'Verified',
      statCorroborated: 'Corroborated',
      statDisputed: 'Disputed',
      statUnverified: 'Unverified',
      statLocked: 'Year locked',
      statMissingPreview: 'No preview',
      jobDiscover: 'Deezer discovery',
      jobPreset: 'Preset discovery',
      jobEnrich: 'Year enrichment',
      jobCheckAudio: 'Preview check',
      dbManage: 'Databases',
      dbManageHint:
        'Every .db file in the data/databases folder is listed automatically. Charts are converted outside the admin page; here you only create, rename, export or import the SQLite files.',
      dbCreateTitle: 'New database',
      dbName: 'Database name',
      dbChartName: 'Chart name (optional)',
      dbChartDate: 'Chart date',
      dbCreateHint:
        'One chart per database (or none). The new database becomes selected and imports go straight into it.',
      dbCreate: 'Create & select',
      dbIoTitle: 'Selected database',
      dbExport: 'Export .db',
      dbImport: 'Import .db…',
      dbImportOverwrite: 'Overwrite an existing database with the same name',
      dbImportActivate: 'Select the imported database',
      dbListTitle: 'All databases',
      dbCreated: 'Database created: {name}',
      dbCreateFailed: 'Could not create the database: {error}',
      dbRenamed: 'Database renamed: {name}',
      dbDelete: 'Delete',
      dbDeletePrompt: 'Delete database {name}? Type the name to confirm (the file is archived in data/deleted_databases, not erased):',
      dbDeleteMismatch: 'The typed name does not match; nothing was deleted.',
      dbDeleted: 'Database deleted: {name} (archived in {folder})',
      dbDeleteFailed: 'Could not delete the database: {error}',
      dbRenameFailed: 'Could not rename the database: {error}',
      dbExportStarted: 'Exporting {name}…',
      dbExportFailed: 'Export failed: {error}',
      dbImportStarted: 'Importing {file}…',
      dbImported: 'Database imported: {name}',
      dbImportFailed: 'Import failed: {error}',
      dbImportPick: 'Choose an .db file to import.',
      dbNameRequired: 'Enter a database name.',
      dbRenamePrompt: 'New name for database {name}:',
      dbOpen: 'Select',
      dbActive: 'active',
      dbSongs: '{n} songs',
      dbEntries: '{n} chart entries',
      dbForeign: 'outside data/databases',
      dbBuiltin: 'built-in',
      dbScratch: 'scratch catalog — not chart data',
      dbFactsName: 'Name',
      dbFactsPath: 'File',
      dbFactsSongs: 'Songs',
      dbFactsEntries: 'Chart entries',
      dbFactsChart: 'Chart',
      dbFactsNone: 'no chart',
      collectTarget: 'Imports into:',
      chartMetaTitle: 'Database chart',
      chartMetaHint:
        'One chart belongs to this database (or none). Chart entries carry their own date and rank; the song year is separate. Chart files are produced outside the admin page.',
      chartMetaSource: 'Chart key',
      chartMetaRankType: 'Ranking type',
      chartMetaSourceUrl: 'Chart source URL',
      chartMetaClear: 'No chart',
      chartMetaSaved: 'Database chart saved',
      chartMetaCleared: 'Chart metadata cleared',
      chartMetaFailed: 'Could not save the chart metadata: {error}',
      chartMetaEmpty: 'No chart metadata yet for this database.',
      chartNone: 'none',
      chartMetaSummary: 'Chart: {name} · {entries} entries · years {years}',
      chartMetaYears: '{n} chart years',
      rankTypeRanked: 'Ranked (1 = best)',
      rankTypeDuration: 'Ordered by weeks on chart',
      rankTypeUnranked: 'Unranked list',
      specTitle: 'Song database format specification',
      specFailed: 'Could not load the specification: {error}',
      deezerLinksTitle: 'Missing Deezer links',
      deezerLinksHint:
        'Deezer = playback. Searches try fallback spellings (punctuation removed, accents folded, loose title+artist). Songs with only a local audio clip are listed separately.',
      mbLinksTitle: 'Missing MusicBrainz links',
      mbLinksHint:
        'MusicBrainz is the primary year source. Missing recording links are searched with fallback spellings; finding a recording also stores its release year as evidence.',
      discogsLinksTitle: 'Missing Discogs links',
      discogsLinksHint:
        'Discogs releases identify the song and cross-check the year; they never set a year alone. Needs DISCOGS_PAT in .env.',
      linkRescan: 'Rescan',
      linkRepair: 'Repair now',
      linkRepairAll: 'Repair all in background',
      repairLimit: 'Max songs',
      onlyMissingYear: 'Only songs without a year',
      linkSummary:
        '{linked} / {total} linked · {missing} missing · {clipOnly} local clip only · {noYear} without year',
      linkNotConfigured: 'Not configured — set DISCOGS_PAT in .env.',
      linkRepairStarted: '{provider}: repairing up to {n} songs…',
      linkRepairQueued: '{provider}: full repair queued',
      linkRepairDone: '{provider}: {linked} linked, {failed} still missing',
      linkRepairFailed: '{provider} repair failed: {error}',
      linkSample: 'Missing (first {n}): {list}',
      jobsHint:
        'Provider work runs a few jobs in parallel (rate limits are shared); catalog imports wait for them. Use the buttons on a job to pause, resume, cancel or prioritize it.',
      statusPausing: 'pausing',
      statusPaused: 'paused',
      statusCancelling: 'cancelling',
      statusCancelled: 'cancelled',
      agoNow: 'just now',
      agoSeconds: '{n} s ago',
      agoMinutes: '{n} min ago',
      jobLastReport: 'last activity {ago}',
      jobAction_pause: 'Pause',
      jobAction_resume: 'Resume',
      jobAction_cancel: 'Cancel',
      jobAction_prioritize: 'Priority',
      jobActionDone_pause: 'Job pausing',
      jobActionDone_resume: 'Job resumed',
      jobActionDone_cancel: 'Job cancelled',
      jobActionDone_prioritize: 'Job set to run first',
      jobActionFailed: 'Job action failed: {error}',
      jobsParallel: 'Parallel jobs',
      jobsWorkers: '{n} worker(s) · {running} running',
      jobsParallelSaved: '{n} parallel job(s)',
      jobProgressDetail: '{done} of {total} · last activity {last}',
      discSubmitTip: 'Start the Deezer search and add the found songs to the selected database.',
      discResetTip: 'Clear the discovery form.',
      dbCreateTip: 'Create the named SQLite catalog and select it.',
      dbExportTip: 'Download the selected database as a whole .db file.',
      dbImportTip: 'Upload a .db file as a new (or replaced) catalog.',
      jobSourceCheck: 'Missing-link repair',
      thLinks: 'Links',
      linkFilter: 'Link',
      anyLink: 'Any link state',
      linkFilterDeezer: 'Linked to Deezer',
      linkFilterMusicBrainz: 'Linked to MusicBrainz',
      linkFilterDiscogs: 'Linked to Discogs',
      linkMissing: 'no {provider}',
      deezerPreview: 'Deezer preview',
      localPreview: 'Local preview (audio clip)',
      save: 'Save',
      chartTop3: 'Top 3',
      chartsSection: 'Chart entries',
      clipSection: 'Recorded audio clip (YouTube source)',
      clipCandidate: 'clip?',
      clipCandidateHint:
        'A video is identified but no clip is built yet — press “Download audio clip” to download and cut it.',
      secondSourceTitle: 'Second source',
      secondSourceHint2:
        'Source the year from any reference (Wikipedia, Discogs, label discography, book…). It is stored as an auditable evidence row and only a manual override can make the year playable.',
      secondSourceAdd: 'Add second source',
      secondSourceSaved: 'Second source saved',
      openGame: 'Open the game',

      identify: 'Identify (Discogs → YouTube → LLM)',
      identifyRunning: 'Identifying… (Discogs, YouTube, LLM)',
      identifyDone: 'Identification ready',
      identifyFailed: 'Identification failed: {error}',
      identifyResult: 'Discogs: {discogs} · YouTube: {video} · LLM: {llm}',
      identifyYearApplied: 'Identified year applied: {year} (locked, source stored as evidence)',
      identifyNone: 'No candidates',
      chartYearUse: 'Use chart year {year}',
      chartYearHint:
        'No year is set yet. This song already has chart entries — apply a chart year in one click, optionally cross-checking it with Discogs.',
      chartYearCrosscheck: 'Cross-check with Discogs',
      chartYearRunning: 'Applying chart year {year}…',
      chartYearSaved: 'Chart year {year} applied and locked',
      chartYearFailed: 'Could not apply chart year: {error}',
      openDiscogs: 'Discogs release ↗',
      openVideo: 'YouTube candidate ↗',
      llmConfidence: 'confidence {value}',
      evidenceHint: 'These rows only help identify the song; they never set the gameplay year.',
      evidenceDismiss: 'Dismiss',
      evidenceActivate: 'Restore',
      evidenceDismissed: 'dismissed',
      clipHint:
        'Recorded audio for songs without a Deezer preview: identify it (Discogs → YouTube → LLM), download it on the server and cut a ~30 s clip. The identified year is applied and locked when one is found.',
      clipSearch: 'Find video',
      clipDownload: 'Download audio clip',
      clipNoClip: 'No clip yet.',
      clipRunning: 'Building clip…',
      clipReady: 'Clip ready: {title} from {start}',
      clipFailed: 'Clip failed: {error}',
      clipToolsMissing: 'Missing tools: {tools}. Install ffmpeg/ffprobe and yt-dlp on the server.',
      clipDownloaded: 'Audio clip built',
      clipDeleted: 'Audio clip deleted',
      clipSource: 'clip',
      clipAudition: 'Play clip',
      clipDelete: 'Delete clip',
      clipCandidates: 'Candidates (by score)',
      clipLegal:
        'YouTube downloads are copyrighted audio; use only for private testing until the legal side is reviewed.',

      chartsEmpty: 'No chart placements recorded.',
      chartWeeksShort: '{n} weeks',
      chartPeakShort: 'peak #{n}',
      globalTitle: 'Global song database',
      globalHint:
        'Shared deduplicated cache so each song is checked and enriched once across catalogs.',
      globalSyncBtn: 'Sync current database',
      globalCheckBtn: 'Check current database',
      globalSyncStarted: 'Global song database sync queued',
      globalNoStats: 'No global song data yet.',
      globalStats: '{songs} songs · {enriched} enriched · {deezer} with Deezer',
      globalClips: '{clips} with a local audio clip · {charts} with chart placements',
      globalSources: 'Registered databases',
      globalCheckResult:
        '{songs} local songs · {matched} in global DB · {dupes} duplicate groups · {missing} missing from global DB',
      globalCheckDone: 'Local check finished (global DB)',
      globalCheckFailed: 'Global check failed: {error}',
      statusQueued: 'queued',
      statusRunning: 'running',
      statusDone: 'done',
      statusError: 'error',
      jobsBadge: '{n} active',
      discoverStarted: 'Discovery queued',
      presetStarted: 'Preset started: {name}',
      enrichQueued: 'Enrichment queued',
      checkQueued: 'Preview check queued',
      jobFinished: '{job} finished: {message}',
      jobFailed: '{job} failed: {error}',
      pageInfo: 'Page {page} of {pages} · {total} songs',
      catalogCount: 'Showing {from}–{to} of {total} songs',
      selectedCount: '{n} selected',
      selectRow: 'Select {title} by {artist}',
      selectPage: 'Select all songs on this page',
      play: 'Play audio',
      pause: 'Pause audio',
      noAudioTitle: 'No audio available',
      edit: 'Edit',
      previewOk: 'OK',
      previewMissing: 'Missing',
      previewUnchecked: 'Unchecked',
      previewBad: 'Failed',
      bulkUpdated: '{n} songs updated',
      selectFirst: 'Select at least one song first.',
      verifyDone: 'Checked {checked} songs, {changed} changed.',
      statsRefreshFailed: 'Could not refresh catalog data: {error}',
      secOrganize: 'Organize',
      secOverride: 'Manual year override',
      secTracks: 'Deezer preview and tracks',
      secDeezerHint:
        'These controls only work for the 30-second Deezer preview of the linked Deezer track; they do not affect the recorded audio clip below.',
      noDeezerTrack: 'No Deezer track',
      noDeezerHint:
        'No Deezer track matched this song. Refresh / check / play Deezer preview are unavailable; use the recorded audio clip below.',
      playDeezerPreview: 'Play Deezer preview',
      deezerPreviewUnavailable: 'No Deezer preview URL for this song — use Refresh preview.',
      secEvidence: 'Year evidence',
      secAudits: 'Audit history',
      titleLabel: 'Title',
      artistLabel: 'Artist',
      scopeLabel: 'Scope',
      genresLabel: 'Genres',
      activeLabel: 'Active (included in game selection)',
      yearLabel: 'Year',
      yearDateLabel: 'Date (YYYY, YYYY-MM or YYYY-MM-DD)',
      yearStatusLabel: 'Status',
      overrideNoteLabel: 'Reason / evidence note',
      overrideNotePh: 'e.g. Single release 1975-11-21, confirmed on label discography',
      sourceUrlLabel: 'Source URL (optional)',
      sourceLabel: 'Source (second source)',
      sourcePlaceholder: 'e.g. Wikipedia, Discogs, label discography',
      sourceDetailLabel: 'What does the source say? (optional)',
      sourceDetailPlaceholder: 'e.g. “single released 1975, catalogue S 123” or the cited sentence',
      secondSourceHint:
        'The year you enter is the manual decision (locked). A named second source is stored as its own evidence row with its URL, so the review stays auditable.',
      sourceUrlRequired: 'Give the URL of the second source.',
      sourceUrlLabel: 'Evidence URL',
      secondSourceBadge: 'second source',

      saveMeta: 'Save organization',
      saveOverride: 'Save override & lock year',
      overrideHint:
        'Manual overrides are locked against automatic enrichment. The year must be between 1000 and 2100.',
      unlockYear: 'Unlock year & re-resolve',
      refreshPreviewBtn: 'Refresh preview',
      checkPreviewBtn: 'Check preview',
      playPreviewBtn: 'Play preview',
      playAudioBtn: 'Play audio',
      deezerLink: 'Deezer ↗',
      mbLink: 'MusicBrainz ↗',
      wdLink: 'Wikidata ↗',
      albumLabel: 'Album',
      durationLabel: 'Duration',
      isrcLabel: 'ISRC',
      releaseDateLabel: 'Release date (hint)',
      preferredYes: 'preferred track',
      evidenceEmpty: 'No evidence rows yet. Run enrichment to query MusicBrainz.',
      auditsEmpty: 'No admin changes recorded yet.',
      tracksEmpty: 'No external tracks attached.',
      fetchedLabel: 'fetched',
      matchLabel: 'score',
      metaSaved: 'Song organization saved',
      overrideSaved: 'Year override saved and locked',
      yearUnlocked: 'Year unlocked and re-resolved',
      noteRequired: 'Add a note explaining the evidence before locking the year.',
      yearRequired: 'A valid year is required.',
      dateInvalid: 'Use YYYY, YYYY-MM or YYYY-MM-DD for the date.',
      noChanges: 'Nothing changed.',
      previewRefreshed: 'Preview refreshed from Deezer',
      previewFailed: 'Could not refresh preview: {error}',
      previewCheckOk: 'Preview reachable ({detail})',
      previewCheckFail: 'Preview check failed: {detail}',
      playError: 'Playback failed. The preview URL may have expired — try refreshing it.',
      clipPlayError:
        'The clip could not be played. Check the song dialog (try “Download audio clip” again if the file is missing).',
      noPreviewPlay:
        'This song has no playable audio yet. Download an audio clip or refresh the Deezer preview.',
      previewHint: 'Deezer preview (30 s) — hint date: {date}',
      clipPlaying: 'Playing the recorded audio clip',
      noYear: 'no year',
      lockedBadge: 'locked',
      rerun: '↻ Re-run',
      rerunLoaded: 'Parameters loaded into the form',
      runResult:
        'found {found} · new songs {songs} · extra tracks {tracks} · skipped {skipped}',
      runModeTracks: 'track search',
      runModePlaylist: 'playlist',
      runModePlaylistId: 'playlist ID',
      runModeArtist: 'artist',
      emptyValue: '∅',
      yes: 'yes',
      no: 'no',
      auditChange: '{key}: {before} → {after}',
      msgEnterSearch: 'Enter a search query, artist or track title.',
      msgEnterArtist: 'Enter an artist or band name.',
      msgEnterPlaylist: 'Enter a playlist name.',
      msgEnterPlaylistId: 'Enter a Deezer playlist ID or URL.',
      chooseStatus: 'Choose at least one status to enrich.',
      loadingSong: 'Loading song…',
      errorGeneric: 'Something went wrong: {error}',
    },
    hu: {
      brandSub: 'Gyűjteményi konzol',
      tagline:
        'Slágerek felfedezése, évsorrend-ellenőrzés és rendszerezés – a zene közvetlenül a Deezerről szól.',
      scrapeNav: '⌕ Gyűjtés',
      backToConsole: '← Konzol',
      scrapeSub: 'Slágerlista-gyűjtés',
      scrapeTagline: 'Dalok gyűjtése a Deezerről a kiválasztott katalógusadatbázisba.',
      scrapeHint: 'Minden itt gyűjtött dal a kiválasztott adatbázisba kerül.',
      scrapeFooter: 'SlágerSor · slágerlista-gyűjtés · az importok a kiválasztott SQLite adatbázisba kerülnek',
      database: 'Adatbázis',
      playGame: 'Játék',
      deezerGaps: 'Hiányzó Deezer-linkek keresése',
      deezerGapHint:
        'Újrapróbálja a Deezer-keresést az aktív adatbázis azon dalainál, amelyeknek nincs Deezer-változatuk (a korábbi listaimport nem találta meg őket).',
      deezerGapScan: 'Átvizsgálás',
      deezerGapRun: 'Javítás a háttérben',
      deezerGapResult: '{missing} dal Deezer nélkül ({checked} már próbálva) · {repaired} javítva',
      deezerGapQueued: 'Deezer-hiány javítás sorba állítva',
      deezerGapFailed: 'A hiányjavítás nem sikerült: {error}',
      jobDeezerGaps: 'Deezer-hiány javítás',
      jobGlobalSync: 'Globális dal szinkron',
      dbRename: 'Átnevezés',
      anyRankType: 'Nincs megadva',
      statLocalPreview: 'Helyi klip',
      databaseSwitched: 'Adatbázis váltva: {name}',
      databaseSwitchFailed: 'Nem sikerült váltani az adatbázist: {error}',
      refresh: 'Frissítés',
      collectTitle: 'Gyűjtés a Deezerről',
      collectHint:
        'Nyilvános keresés API-kulcs nélkül. A 30 másodperces előzetesek mindig a Deezerről streamelnek – nincs szükség offline csomagokra.',
      presets: 'Válogatott sablonok',
      noPresets: 'Nincsenek elérhető sablonok.',
      presetRun: 'Sablon futtatása',
      presetQueries: '{n} lista lekérdezés',
      mode: 'Keresés típusa',
      modeTracks: 'Dal keresése',
      modeArtist: 'Előadó / zenekar népszerű dalai',
      modePlaylist: 'Lejátszási lista neve',
      modePlaylistId: 'Lejátszási lista ID vagy URL',
      query: 'Keresőszöveg',
      artist: 'Előadó / zenekar',
      track: 'Dal cím kulcsszavai',
      playlist: 'Lejátszási lista neve',
      playlistId: 'Deezer lejátszási lista ID vagy URL',
      limit: 'Dalok száma',
      maxPlaylists: 'Importálandó listák',
      genres: 'Műfajok az új dalokhoz',
      bypassCache: 'HTTP gyorsítótár megkerülése',
      startDiscovery: 'Gyűjtés indítása',
      clearForm: 'Törlés',
      hideLog: 'Napló elrejtése',
      showLog: 'Napló mutatása',
      verifyTitle: 'Év-státusz újraszámítása',
      verifyHint:
        'Elsődleges forrás a MusicBrainz; a Wikidata a hivatkozott MBID-ket ellenőrzi. A kézi zárolást semmi nem írja felül.',
      scopeFilter: 'Hatókör',
      allScopes: 'Minden hatókör',
      wikidataCheck: 'Wikidata ellenőrzés',
      discogsCheck: 'Discogs ellenőrzés (DISCOGS_PAT kell, ingyenes token)',
      enrichBtn: 'Dalok ellenőrzése',
      verifyBtn: 'Státuszok újraszámítása most',
      verifyScope: 'Dalok',
      verifyScopeAll: 'Minden dal (alapértelmezett)',
      verifyScopeOpen: 'Csak eldöntetlen / vitatott',
      verifyScopeLocked: 'Csak zárolt évek',
      enrichTitle: 'Zenei metaadatok lekérése (Deezer, MusicBrainz, Discogs)',
      enrichHint:
        'Opcionális és lassú: hiányzó bizonyítékokat kér le és tárol a kiválasztott dalokhoz (sebességkorlátos, háttérben fut). Általában a fenti hiányzó linkek szekciók az első lépés.',
      verifyTiming:
        'A MusicBrainz másodpercenként kb. 1 kérést enged, ezért az ellenőrzés a háttérben fut.',
      jobsTitle: 'Háttérfeladatok',
      noJobs: 'Ebben a munkamenetben még nincs feladat.',
      catalogTitle: 'Dalok katalógusa',
      searchLabel: 'Keresés a katalógusban',
      status: 'Státusz',
      anyStatus: 'Bármely státusz',
      preview: 'Előzetes',
      chartFilters: 'Slágerlistás helyezések',
      chartSource: 'Slágerlista',
      chartAnySource: 'Bármely slágerlista',
      chartGroupScraped: 'Gyűjtött listák (slagerlistak, Táncdalfesztivál)',
      chartGroupLocal: 'Helyi listák (Billboard, DE, UK, HU)',
      chartYear: 'Lista éve',
      chartAnyYear: 'Bármely év',
      chartTop: 'Legjobb helyezés',
      chartAnyRank: 'Bármely helyezés',
      chartTop5: 'Top 5',
      chartTop10: 'Top 10',
      chartTop20: 'Top 20',
      chartTop50: 'Top 50',
      thChart: 'Lista',
      chartNoRank: 'helyezés nélkül',
      chartDuration: '{n}. a listán',
      chartBest: '#{rank}',
      chartYearsLabel: 'Listás évek: {years}',
      chartFilterHint: 'pl. Billboard 1975-ből, top 5',
      anyPreview: 'Bármilyen előzetes állapot',
      withPreview: 'Van előzetes (Deezer vagy helyi)',
      noPreview: 'Nincs előzetes',
      playable: 'Játszható',
      anyPlayable: 'Játszható vagy nem',
      playableOnly: 'Csak játszható',
      nonPlayable: 'Nem játszható',
      active: 'Aktív',
      anyActive: 'Aktív + archivált',
      activeOnly: 'Aktív',
      inactiveOnly: 'Inaktív',
      locked: 'Zárolt',
      anyLock: 'Bármilyen zárolás',
      lockedOnly: 'Zárolt',
      unlockedOnly: 'Nincs zárolva',
      sort: 'Rendezés',
      sortIdAsc: 'Legrégebbi elöl',
      sortIdDesc: 'Legújabb elöl',
      sortYearAsc: 'Év ↑',
      sortYearDesc: 'Év ↓',
      sortArtist: 'Előadó A–Z',
      sortTitle: 'Cím A–Z',
      sortChartYearAsc: 'Év ↑ (cím szerint)',
      sortChartYearDesc: 'Év ↓ (cím szerint)',
      sortStatus: 'Státusz',
      sortUpdated: 'Legutóbb módosított',
      perPage: 'Laponként',
      reset: 'Alaphelyzet',
      scope: 'Hatókör',
      anyScope: 'Bármely hatókör',
      genresFilter: 'Műfajok',
      anyGenre: 'Bármely műfaj',
      setScope: 'Hatókör beállítása',
      addGenre: '+ Műfaj',
      removeGenre: '− Műfaj',
      activate: 'Aktiválás',
      deactivate: 'Deaktiválás',
      enrichSelected: 'Kijelöltek ellenőrzése',
      checkSelected: 'Előzetesek ellenőrzése',
      clearSelection: 'Kijelölés törlése',
      thSong: 'Dal',
      thYear: 'Év',
      thStatus: 'Státusz',
      thGenres: 'Műfajok',
      thScope: 'Hatókör',
      thPreview: 'Előzetes',
      thActions: 'Műveletek',
      noSongs: 'Egy dal sem felel meg a szűrőknek.',
      noSongsHint:
        'Importáld a régi listát a CLI-ből, futtass egy sablont, vagy tágíts a szűrőkön.',
      loading: 'Betöltés…',
      prev: '← Előző',
      next: 'Következő →',
      footerNote:
        'SlágerSor gyűjteményi konzol · SQLite katalógus · A hang előzetesek a Deezerről streamelnek',
      nowPlaying: 'Most szól',
      phQuery: 'pl. Bohemian Rhapsody',
      phArtist: 'pl. Queen',
      phTrack: 'pl. Bohemian Rhapsody',
      phPlaylist: 'pl. magyar 80-as évek slágerek',
      phPlaylistId: 'https://www.deezer.com/playlist/123456789',
      phFilter: 'Keresés címre, előadóra, albumra…',
      statTotal: 'Összes dal',
      statPlayable: 'Játszható',
      statVerified: 'Ellenőrzött',
      statCorroborated: 'Megerősített',
      statDisputed: 'Vitatott',
      statUnverified: 'Ellenőrizetlen',
      statLocked: 'Zárolt év',
      statMissingPreview: 'Nincs előzetes',
      jobDiscover: 'Deezer gyűjtés',
      jobPreset: 'Sablon gyűjtés',
      jobEnrich: 'Év ellenőrzés',
      jobCheckAudio: 'Előzetes ellenőrzés',
      dbManage: 'Adatbázisok',
      dbManageHint:
        'A data/databases mappában lévő minden .db fájl automatikusan megjelenik. A slágerlisták átalakítása az admin oldalon kívül történik; itt csak létrehozhatod, átnevezheted, exportálhatod vagy importálhatod az SQLite fájlokat.',
      dbCreateTitle: 'Új adatbázis',
      dbName: 'Adatbázis neve',
      dbChartName: 'Slágerlista neve (opcionális)',
      dbChartDate: 'Slágerlista dátuma',
      dbCreateHint:
        'Adatbázisonként egy slágerlista (vagy egy sem). Az új adatbázis lesz kiválasztva, és az importok közvetlenül ebbe kerülnek.',
      dbCreate: 'Létrehozás és kiválasztás',
      dbIoTitle: 'Kiválasztott adatbázis',
      dbExport: '.db exportálása',
      dbImport: '.db importálása…',
      dbImportOverwrite: 'Meglévő, azonos nevű adatbázis felülírása',
      dbImportActivate: 'Az importált adatbázis kiválasztása',
      dbListTitle: 'Összes adatbázis',
      dbCreated: 'Adatbázis létrehozva: {name}',
      dbCreateFailed: 'Nem sikerült létrehozni az adatbázist: {error}',
      dbRenamed: 'Adatbázis átnevezve: {name}',
      dbDelete: 'Törlés',
      dbDeletePrompt: 'Törlöd a(z) {name} adatbázist? Írd be a nevét megerősítésként (a fájl a data/deleted_databases mappába kerül, nem törlődik véglegesen):',
      dbDeleteMismatch: 'A beírt név nem egyezik; nem történt törlés.',
      dbDeleted: 'Adatbázis törölve: {name} (archívum: {folder})',
      dbDeleteFailed: 'Nem sikerült törölni az adatbázist: {error}',
      dbRenameFailed: 'Nem sikerült átnevezni az adatbázist: {error}',
      dbExportStarted: '{name} exportálása…',
      dbExportFailed: 'Az export nem sikerült: {error}',
      dbImportStarted: '{file} importálása…',
      dbImported: 'Adatbázis importálva: {name}',
      dbImportFailed: 'Az import nem sikerült: {error}',
      dbImportPick: 'Válassz importálandó .db fájlt.',
      dbNameRequired: 'Adj meg adatbázis-nevet.',
      dbRenamePrompt: 'Az adatbázis új neve: {name}',
      dbOpen: 'Kiválasztás',
      dbActive: 'aktív',
      dbSongs: '{n} dal',
      dbEntries: '{n} lista-bejegyzés',
      dbForeign: 'a data/databases mappán kívül',
      dbBuiltin: 'beépített',
      dbScratch: 'átmeneti katalógus — nem listás adat',
      dbFactsName: 'Név',
      dbFactsPath: 'Fájl',
      dbFactsSongs: 'Dalok',
      dbFactsEntries: 'Lista-bejegyzések',
      dbFactsChart: 'Slágerlista',
      dbFactsNone: 'nincs lista',
      collectTarget: 'Import helye:',
      chartMetaTitle: 'Adatbázis slágerlistája',
      chartMetaHint:
        'Ehhez az adatbázishoz egy slágerlista tartozik (vagy egy sem). A lista-bejegyzések saját dátummal és helyezéssel rendelkeznek; a dal éve ettől független. A listafájlokat az admin oldalon kívül készítik.',
      chartMetaSource: 'Lista kulcsa',
      chartMetaRankType: 'Rangsorolás típusa',
      chartMetaSourceUrl: 'Lista forrás URL',
      chartMetaClear: 'Nincs lista',
      chartMetaSaved: 'Adatbázis slágerlista mentve',
      chartMetaCleared: 'A slágerlista metaadatai törölve',
      chartMetaFailed: 'Nem sikerült menteni a slágerlista metaadatait: {error}',
      chartMetaEmpty: 'Ehhez az adatbázishoz még nincs slágerlista-metaadat.',
      chartNone: 'nincs',
      chartMetaSummary: 'Lista: {name} · {entries} bejegyzés · évek: {years}',
      chartMetaYears: '{n} lista év',
      rankTypeRanked: 'Rangsorolt (1 = legjobb)',
      rankTypeDuration: 'Listás hetek szerint rendezve',
      rankTypeUnranked: 'Rangsorolatlan lista',
      specTitle: 'Dalos adatbázis-formátum specifikáció',
      specFailed: 'Nem sikerült betölteni a specifikációt: {error}',
      deezerLinksTitle: 'Hiányzó Deezer-linkek',
      deezerLinksHint:
        'Deezer = lejátszás. A keresés tartalék írásmódokat is próbál (írásjelek nélkül, ékezetek nélkül, laza cím+előadó). A csak helyi hangklippel rendelkező dalok külön látszanak.',
      mbLinksTitle: 'Hiányzó MusicBrainz-linkek',
      mbLinksHint:
        'A MusicBrainz az elsődleges évforrás. A hiányzó felvétel-linkeket tartalék írásmódokkal keresi; találat esetén a kiadás évét is bizonyítékként menti.',
      discogsLinksTitle: 'Hiányzó Discogs-linkek',
      discogsLinksHint:
        'A Discogs kiadások azonosítják a dalt és egyeztetik az évet; önmagukban soha nem állítanak be évet. DISCOGS_PAT szükséges a .env-ben.',
      linkRescan: 'Újraellenőrzés',
      linkRepair: 'Javítás most',
      linkRepairAll: 'Összes javítása háttérben',
      repairLimit: 'Max. dal',
      onlyMissingYear: 'Csak év nélküli dalok',
      linkSummary:
        '{linked} / {total} kapcsolva · {missing} hiányzik · {clipOnly} csak helyi klip · {noYear} év nélkül',
      linkNotConfigured: 'Nincs beállítva — add meg a DISCOGS_PAT-ot a .env-ben.',
      linkRepairStarted: '{provider}: legfeljebb {n} dal javítása…',
      linkRepairQueued: '{provider}: teljes javítás sorba állítva',
      linkRepairDone: '{provider}: {linked} kapcsolva, {failed} még hiányzik',
      linkRepairFailed: '{provider} javítás sikertelen: {error}',
      linkSample: 'Hiányzó (első {n}): {list}',
      jobsHint:
        'A szolgáltatói munka néhány feladatot párhuzamosan futtat (a sebességkorlátok közösek); a katalógus-importok megvárják őket. A feladat gombjaival szüneteltethető, folytatható, megszakítható vagy előrébb sorolható.',
      statusPausing: 'szüneteltetés…',
      statusPaused: 'szüneteltetve',
      statusCancelling: 'megszakítás…',
      statusCancelled: 'megszakítva',
      agoNow: 'most',
      agoSeconds: '{n} mp-e',
      agoMinutes: '{n} perce',
      jobLastReport: 'utolsó jelzés: {ago}',
      jobAction_pause: 'Szünet',
      jobAction_resume: 'Folytatás',
      jobAction_cancel: 'Megszakítás',
      jobAction_prioritize: 'Előre',
      jobActionDone_pause: 'A feladat szünetel',
      jobActionDone_resume: 'A feladat folytatódik',
      jobActionDone_cancel: 'A feladat megszakítva',
      jobActionDone_prioritize: 'A feladat előre sorolva',
      jobActionFailed: 'A feladat művelete sikertelen: {error}',
      jobsParallel: 'Párhuzamos feladatok',
      jobsWorkers: '{n} munkaszál · {running} fut',
      jobsParallelSaved: '{n} párhuzamos feladat',
      jobProgressDetail: '{done} / {total} · utolsó aktivitás: {last}',
      discSubmitTip: 'Deezer-keresés indítása, a talált dalok a kiválasztott adatbázisba kerülnek.',
      discResetTip: 'A gyűjtő űrlap törlése.',
      dbCreateTip: 'A megadott nevű SQLite-katalógus létrehozása és kiválasztása.',
      dbExportTip: 'A kiválasztott adatbázis letöltése egy teljes .db fájlként.',
      dbImportTip: '.db fájl feltöltése új (vagy lecserélendő) katalógusként.',
      jobSourceCheck: 'Hiányzó linkek javítása',
      thLinks: 'Linkek',
      linkFilter: 'Link',
      anyLink: 'Bármilyen linkállapot',
      linkFilterDeezer: 'Deezerhez kapcsolva',
      linkFilterMusicBrainz: 'MusicBrainzhez kapcsolva',
      linkFilterDiscogs: 'Discogshoz kapcsolva',
      linkMissing: 'nincs {provider}',
      deezerPreview: 'Deezer előzetes',
      localPreview: 'Helyi előzetes (hangklip)',
      save: 'Mentés',
      chartTop3: 'Top 3',
      chartsSection: 'Slágerlista-bejegyzések',
      clipSection: 'Rögzített hangklip (YouTube-forrás)',
      clipCandidate: 'klip?',
      clipCandidateHint:
        'A videó azonosítva van, de a klip még nincs legyártva – nyomd meg a „Hangklip letöltése” gombot.',
      secondSourceTitle: 'Második forrás',
      secondSourceHint2:
        'Az évet bármilyen forrásból igazolhatod (Wikipédia, Discogs, kiadói diszkográfia, könyv…). Ellenőrizhető bizonyíték-sorként tároljuk; csak a kézi felülírás teheti lejátszhatóvá az évet.',
      secondSourceAdd: 'Második forrás hozzáadása',
      secondSourceSaved: 'Második forrás elmentve',
      openGame: 'Játék megnyitása',

      identify: 'Azonosítás (Discogs → YouTube → LLM)',
      identifyRunning: 'Azonosítás… (Discogs, YouTube, LLM)',
      identifyDone: 'Az azonosítás kész',
      identifyFailed: 'Az azonosítás nem sikerült: {error}',
      identifyResult: 'Discogs: {discogs} · YouTube: {video} · LLM: {llm}',
      identifyYearApplied: 'Azonosított év beállítva: {year} (zárolva, a forrás bizonyítékként eltárolva)',
      identifyNone: 'Nincs jelölt',
      chartYearUse: 'Slágerlista éve: {year}',
      chartYearHint:
        'Még nincs beállított év. A dalhoz tartoznak slágerlista-bejegyzések – egy kattintással alkalmazhatod a slágerlista évét, opcionálisan Discogs-egyeztetéssel.',
      chartYearCrosscheck: 'Discogs egyeztetés',
      chartYearRunning: '{year} slágerlista év alkalmazása…',
      chartYearSaved: '{year} slágerlista év beállítva és zárolva',
      chartYearFailed: 'Nem sikerült a slágerlista évét alkalmazni: {error}',
      openDiscogs: 'Discogs kiadás ↗',
      openVideo: 'YouTube jelölt ↗',
      llmConfidence: 'megbízhatóság {value}',
      evidenceHint: 'Ezek a sorok csak az azonosítást segítik; a játékévet soha nem állítják be.',
      evidenceDismiss: 'Elvetés',
      evidenceActivate: 'Visszaállítás',
      evidenceDismissed: 'elvetve',
      clipHint:
        'Rögzített hang Deezer-előzetes nélküli dalokhoz: azonosítsd (Discogs → YouTube → LLM), töltsd le a szerveren, és vágj belőle kb. 30 mp-es klipet. Ha talál évet, azt beállítja és zárolja.',
      clipSearch: 'Videó keresése',
      clipDownload: 'Hangklip letöltése',
      clipNoClip: 'Még nincs klip.',
      clipRunning: 'Klip készítése…',
      clipReady: 'Klip kész: {title} innen: {start}',
      clipFailed: 'A klip nem készült el: {error}',
      clipToolsMissing: 'Hiányzó eszközök: {tools}. Telepítsd a szerverre az ffmpeg/ffprobe és a yt-dlp programot.',
      clipDownloaded: 'Hangklip elkészült',
      clipDeleted: 'Hangklip törölve',
      clipSource: 'klip',
      clipAudition: 'Klip lejátszása',
      clipDelete: 'Klip törlése',
      clipCandidates: 'Jelöltek (pontszám szerint)',
      clipLegal:
        'A YouTube-letöltés szerzői joggal védett hang; amíg a jogi rész nincs átnézve, csak privát tesztelésre használd.',

      chartsEmpty: 'Nincs rögzített slágerlista-helyezés.',
      chartWeeksShort: '{n} hét',
      chartPeakShort: 'csúcs #{n}',
      globalTitle: 'Globális daladatbázis',
      globalHint:
        'Megosztott, ismétlődésektől mentes gyorsítótár, hogy minden dalt csak egyszer ellenőrizzünk katalógusok között.',
      globalSyncBtn: 'Aktuális adatbázis szinkronizálása',
      globalCheckBtn: 'Aktuális adatbázis ellenőrzése',
      globalSyncStarted: 'Globális daladatbázis szinkron sorba állítva',
      globalNoStats: 'Még nincs globális daladat.',
      globalStats: '{songs} dal · {enriched} ellenőrzött · {deezer} Deezer-párosítással',
      globalClips: '{clips} helyi hangklippel · {charts} slágerlista-helyezéssel',
      globalSources: 'Regisztrált adatbázisok',
      globalCheckResult:
        '{songs} helyi dal · {matched} a globális adatbázisban · {dupes} ismétlődő csoport · {missing} hiányzik a globális adatbázisból',
      globalCheckDone: 'Helyi ellenőrzés kész (globális adatbázis)',
      globalCheckFailed: 'Globális ellenőrzés sikertelen: {error}',
      statusQueued: 'várakozik',
      statusRunning: 'fut',
      statusDone: 'kész',
      statusError: 'hiba',
      jobsBadge: '{n} aktív',
      discoverStarted: 'Gyűjtés beütemezve',
      presetStarted: 'Sablon elindítva: {name}',
      enrichQueued: 'Ellenőrzés beütemezve',
      checkQueued: 'Előzetes ellenőrzés beütemezve',
      jobFinished: '{job} kész: {message}',
      jobFailed: '{job} hiba: {error}',
      pageInfo: '{page}. / {pages}. oldal · {total} dal',
      catalogCount: '{total} dalból {from}–{to} látható',
      selectedCount: '{n} kijelölve',
      selectRow: '{title} – {artist} kijelölése',
      selectPage: 'Az oldal összes dalának kijelölése',
      play: 'Hang lejátszása',
      pause: 'Lejátszás szüneteltetése',
      noAudioTitle: 'Nincs elérhető hang',
      edit: 'Szerkesztés',
      previewOk: 'Rendben',
      previewMissing: 'Hiányzik',
      previewUnchecked: 'Nem ellenőrzött',
      previewBad: 'Hibás',
      bulkUpdated: '{n} dal frissítve',
      selectFirst: 'Előbb jelölj ki legalább egy dalt.',
      verifyDone: '{checked} dal ellenőrizve, {changed} változott.',
      statsRefreshFailed: 'Nem sikerült frissíteni a katalógust: {error}',
      secOrganize: 'Rendszerezés',
      secOverride: 'Kézi év felülírás',
      secTracks: 'Deezer előzetes és dalváltozatok',
      secDeezerHint:
        'Ezek a vezérlők csak a Deezerhez kapcsolt dal 30 másodperces Deezer-előzetesére vonatkoznak; a lentebbi rögzített hangklipre nincsenek hatással.',
      noDeezerTrack: 'Nincs Deezer-dal',
      noDeezerHint:
        'Ehhez a dalhoz nem találtunk Deezer-dalt. a Deezer-előzetes frissítése / ellenőrzése / lejátszása nem érhető el; használd a lentebbi rögzített hangklipet.',
      playDeezerPreview: 'Deezer-előzetes lejátszása',
      deezerPreviewUnavailable: 'Ehhez a dalhoz nincs Deezer-előzetes URL – használd az Előzetes frissítése gombot.',
      secEvidence: 'Év bizonyítékok',
      secAudits: 'Módosítási napló',
      titleLabel: 'Cím',
      artistLabel: 'Előadó',
      scopeLabel: 'Hatókör',
      genresLabel: 'Műfajok',
      activeLabel: 'Aktív (szerepeljen a játékban)',
      yearLabel: 'Év',
      yearDateLabel: 'Dátum (ÉÉÉÉ, ÉÉÉÉ-HH vagy ÉÉÉÉ-HH-NN)',
      yearStatusLabel: 'Státusz',
      overrideNoteLabel: 'Indoklás / bizonyíték megjegyzés',
      overrideNotePh: 'pl. Kislemez megjelenés 1975-11-21, kiadói diszkográfia alapján',
      sourceUrlLabel: 'Forrás URL (opcionális)',
      sourceLabel: 'Forrás (második forrás)',
      sourcePlaceholder: 'pl. Wikipédia, Discogs, kiadói diszkográfia',
      sourceDetailLabel: 'Mit mond a forrás? (opcionális)',
      sourceDetailPlaceholder: 'pl. „1975-ben megjelent kislemez, S 123-as katalógusszám” vagy az idézett mondat',
      secondSourceHint:
        'A beírt év a kézi döntés (zárolva). A megnevezett második forrás saját bizonyíték-sorként kerül be az URL-lel, így az ellenőrzés visszakövethető marad.',
      sourceUrlRequired: 'Add meg a második forrás URL-jét.',
      sourceUrlLabel: 'Bizonyíték URL',
      secondSourceBadge: 'második forrás',

      saveMeta: 'Rendszerezés mentése',
      saveOverride: 'Felülírás mentése és zárolás',
      overrideHint:
        'A kézi felülírást zárolás védi az automatikus ellenőrzéssel szemben. Az év 1000 és 2100 között legyen.',
      unlockYear: 'Zárolás feloldása és újraszámolás',
      refreshPreviewBtn: 'Előzetes frissítése',
      checkPreviewBtn: 'Előzetes ellenőrzése',
      playPreviewBtn: 'Előzetes lejátszása',
      playAudioBtn: 'Hang lejátszása',
      deezerLink: 'Deezer ↗',
      mbLink: 'MusicBrainz ↗',
      wdLink: 'Wikidata ↗',
      albumLabel: 'Album',
      durationLabel: 'Hossz',
      isrcLabel: 'ISRC',
      releaseDateLabel: 'Megjelenés dátuma (tipp)',
      preferredYes: 'elsődleges változat',
      evidenceEmpty: 'Még nincs bizonyíték. Indíts ellenőrzést a MusicBrainz lekérdezéshez.',
      auditsEmpty: 'Még nincs adminisztrátori módosítás.',
      tracksEmpty: 'Nincs csatolt külső dalváltozat.',
      fetchedLabel: 'lekérve',
      matchLabel: 'pontszám',
      metaSaved: 'A dal rendszerezése mentve',
      overrideSaved: 'Az év felülírás mentve és zárolva',
      yearUnlocked: 'A zárolás feloldva, az év újraszámolva',
      noteRequired: 'Adj meg indoklást a bizonyítékhoz a zárolás előtt.',
      yearRequired: 'Érvényes év szükséges.',
      dateInvalid: 'A dátum formátuma ÉÉÉÉ, ÉÉÉÉ-HH vagy ÉÉÉÉ-HH-NN legyen.',
      noChanges: 'Nem változott semmi.',
      previewRefreshed: 'Előzetes frissítve a Deezerről',
      previewFailed: 'Nem sikerült frissíteni az előzetest: {error}',
      previewCheckOk: 'Az előzetes elérhető ({detail})',
      previewCheckFail: 'Az előzetes ellenőrzése sikertelen: {detail}',
      playError:
        'A lejátszás nem sikerült. Lehet, hogy az előzetes link lejárt – próbáld frissíteni.',
      clipPlayError:
        'A klipet nem sikerült lejátszani. Nézd meg a dal párbeszédablakát (ha a fájl hiányzik, töltsd le újra a hangklipet).',
      noPreviewPlay:
        'Ehhez a dalhoz még nincs lejátszható hang. Tölts le hangklipet vagy frissítsd a Deezer-előzetest.',
      previewHint: 'Deezer előzetes (30 mp) – tipp dátum: {date}',
      clipPlaying: 'A rögzített hangklip lejátszása',
      noYear: 'nincs év',
      lockedBadge: 'zárolva',
      rerun: '↻ Újrafuttatás',
      rerunLoaded: 'Paraméterek betöltve az űrlapba',
      runResult:
        '{found} találat · {songs} új dal · {tracks} további változat · {skipped} kihagyva',
      runModeTracks: 'dal keresés',
      runModePlaylist: 'lejátszási lista',
      runModePlaylistId: 'lista ID',
      runModeArtist: 'előadó',
      emptyValue: '∅',
      yes: 'igen',
      no: 'nem',
      auditChange: '{key}: {before} → {after}',
      msgEnterSearch: 'Adj meg keresőszöveget, előadót vagy dalcímet.',
      msgEnterArtist: 'Adj meg előadó- vagy zenekarnevet.',
      msgEnterPlaylist: 'Adj meg lejátszási lista nevet.',
      msgEnterPlaylistId: 'Adj meg Deezer lejátszási lista ID-t vagy URL-t.',
      chooseStatus: 'Válassz legalább egy ellenőrizendő státuszt.',
      loadingSong: 'Dal betöltése…',
      errorGeneric: 'Hiba történt: {error}',
    },
  };

  const PLACEHOLDERS = {
    'disc-query': 'phQuery',
    'disc-artist': 'phArtist',
    'disc-track': 'phTrack',
    'disc-playlist': 'phPlaylist',
    'disc-playlist-id': 'phPlaylistId',
  };

  const $ = (sel, root = document) => root.querySelector(sel);

  // API helpers (api/postJson/patchJson) come from fetch-helpers.js.
  const { api, postJson, patchJson } = window.SlS;

  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function safeGet(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  function safeSet(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* ignore storage errors */
    }
  }

  const state = {
    lang:
      safeGet('slagersor.lang') ||
      ((navigator.language || 'en').toLowerCase().startsWith('hu') ? 'hu' : 'en'),
    meta: null,
    databases: null,
    discGenres: new Set(),
    jobs: [],
    activeJobId: null,
    jobPoll: null,
    logCollapsed: false,
  };

  // ---------------------------------------------------------------------
  // Helpers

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
    return String(value ?? '').replace(/[&<>"']/g, (ch) => {
      switch (ch) {
        case '&':
          return '&amp;';
        case '<':
          return '&lt;';
        case '>':
          return '&gt;';
        case '"':
          return '&quot;';
        default:
          return '&#39;';
      }
    });
  }

  function shortMessage(value, max = 320) {
    const text = String(value ?? '')
      .replace(/\s+/g, ' ')
      .trim();
    if (text.length <= max) return text;
    return `${text.slice(0, max - 1)}…`;
  }

  function toast(message, type = '') {
    if (!message) return;
    const box = $('#toasts');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.textContent = shortMessage(message, 600);
    box.appendChild(el);
    while (box.children.length > 3) box.removeChild(box.firstElementChild);
    window.setTimeout(() => el.remove(), type === 'error' ? 6500 : 4200);
  }

  // ---------------------------------------------------------------------
  // Static i18n / option builders

  window.__slT = (key) => t(key);

  function applyStaticI18n() {
    document.documentElement.lang = state.lang;
    document.title = `SlágerSor – ${t('scrapeSub')}`;
    $$('[data-i18n]').forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    for (const [id, key] of Object.entries(PLACEHOLDERS)) {
      const el = document.getElementById(id);
      if (el) el.placeholder = t(key);
    }
    const langBtn = $('#lang-toggle');
    if (langBtn) {
      langBtn.textContent = state.lang === 'en' ? 'HU' : 'EN';
      langBtn.setAttribute('aria-label', state.lang === 'en' ? 'Váltás magyarra' : 'Switch to English');
    }
    const jobToggle = $('#job-toggle-logs');
    if (jobToggle) {
      jobToggle.textContent = state.logCollapsed ? t('showLog') : t('hideLog');
    }
  }

  function fillSelect(select, options, preferred) {
    if (!select) return;
    select.innerHTML = options
      .map((option) => `<option value="${esc(option.value)}">${esc(option.label)}</option>`)
      .join('');
    const values = options.map((option) => String(option.value));
    if (preferred !== undefined && values.includes(String(preferred))) {
      select.value = String(preferred);
    } else if (options.length) {
      select.selectedIndex = 0;
    }
  }

  function scopeLabel(value) {
    const scope = (state.meta?.scopes || []).find((s) => s.value === value);
    if (!scope) return value || '—';
    return state.lang === 'hu' ? scope.label_hu : scope.label_en;
  }

  function genreLabel(slug) {
    const genre = (state.meta?.genres || []).find((g) => g.slug === slug);
    if (!genre) return slug;
    return state.lang === 'hu' ? genre.name_hu : genre.name_en;
  }

  function scopeOptions() {
    return (state.meta?.scopes || []).map((scope) => ({
      value: scope.value,
      label: scopeLabel(scope.value),
    }));
  }

  function renderDiscGenres() {
    const box = $('#disc-genres');
    if (!box || !state.meta) return;
    box.innerHTML = state.meta.genres
      .map(
        (genre) =>
          `<label class="chip"><input type="checkbox" value="${esc(genre.slug)}" ${
            state.discGenres.has(genre.slug) ? 'checked' : ''
          }>${esc(genreLabel(genre.slug))}</label>`
      )
      .join('');
  }

  // ---------------------------------------------------------------------
  // Meta / databases / discovery / jobs

  async function loadMeta() {
    try {
      state.meta = await api('/api/meta');
    } catch (err) {
      toast(t('errorGeneric', { error: err.message }), 'error');
    }
  }


  // ---------------------------------------------------------------------
  // Toasts

  function toast(message, type = '') {
    if (!message) return;
    const box = $('#toasts');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.textContent = shortMessage(message, 600);
    box.appendChild(el);
    while (box.children.length > 3) box.removeChild(box.firstElementChild);
    window.setTimeout(() => el.remove(), type === 'error' ? 6500 : 4200);
  }

  function databaseItems() {
    return [...(state.databases?.items || [])];
  }

  function renderDatabaseSelect() {
    const active = state.databases?.active || null;
    if (active) {
      const label = active.chart_name || '';
      const target = $('#collect-target');
      if (target) target.textContent = active.name + (label ? ` · ${label}` : '');
    }
    renderDatabaseManagement();
  }

  function renderDatabaseManagement() {
    const facts = $('#db-facts');
    const list = $('#db-manage-list');
    const active = state.databases?.active || null;
    if (facts && active) {
      const f = state.chartMeta || {};
      facts.innerHTML = [
        [t('dbFactsName'), active.name],
        [t('dbFactsPath'), active.path || '—'],
        [t('dbFactsSongs'), active.song_count ?? '—'],
        [t('dbFactsEntries'), active.chart_entry_count ?? '—'],
        [
          t('dbFactsChart'),
          f.chart_name ? `${f.chart_name}${f.chart_date ? ` · ${f.chart_date}` : ''}` : t('dbFactsNone'),
        ],
      ]
        .map(([label, value]) => `<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`)
        .join('');
    }
    if (!list) return;
    const items = databaseItems();
    list.innerHTML = items
      .map((item) => {
        const tags = [];
        if (item.active) tags.push(`<span class="badge ok">${esc(t('dbActive'))}</span>`);
        if (item.builtin) tags.push(`<span class="badge muted">${esc(t('dbBuiltin'))}</span>`);
        if (item.name === 'sandbox') {
          tags.push(`<span class="badge warn">${esc(t('dbScratch'))}</span>`);
        }
        if (item.chart_name) tags.push(`<span class="badge muted">${esc(item.chart_name)}</span>`);
        else if (item.chart_entry_count) tags.push(`<span class="badge warn">${esc(t('dbFactsNone'))}</span>`);
        if (item.path && !item.path.includes('/databases/')) {
          tags.push(`<span class="badge warn">${esc(t('dbForeign'))}</span>`);
        }
        const counts = [
          item.song_count === null || item.song_count === undefined ? '' : t('dbSongs', { n: item.song_count }),
          item.chart_entry_count ? t('dbEntries', { n: item.chart_entry_count }) : '',
        ]
          .filter(Boolean)
          .join(' · ');
        // Only files in the writable data/databases folder can be renamed or
        // deleted; the scratch catalog and the running one are protected.
        const renamable = Boolean(item.path) && item.path.includes('/databases/');
        const deletable = renamable && item.name !== 'sandbox' && !item.active;
        return `<div class="db-manage-row${item.active ? ' active' : ''}">
          <div class="db-manage-main">
            <strong>${esc(item.name)}</strong>
            <span class="hint">${esc(counts)}</span>
            <span class="db-manage-tags">${tags.join('')}</span>
            <span class="db-manage-path mono" title="${esc(item.path || '')}">${esc(item.path || '')}</span>
          </div>
          <span class="db-manage-actions">
            <button type="button" class="btn sm" data-db-action="select" data-db="${esc(item.name)}"${
              item.active ? ' disabled' : ''
            }>${esc(t('dbOpen'))}</button>
            ${
              renamable
                ? `<button type="button" class="btn sm ghost" data-db-action="rename" data-db="${esc(
                    item.name
                  )}">${esc(t('dbRename'))}</button>`
                : ''
            }
            <button type="button" class="btn sm ghost" data-db-action="export" data-db="${esc(
              item.name
            )}">${esc(t('dbExport'))}</button>
            ${
              deletable
                ? `<button type="button" class="btn sm ghost danger" data-db-action="delete" data-db="${esc(
                    item.name
                  )}">${esc(t('dbDelete'))}</button>`
                : ''
            }
          </span>
        </div>`;
      })
      .join('');
  }

  async function loadDatabases() {
    try {
      state.databases = await api('/api/databases');
      renderDatabaseSelect();
    } catch (err) {
      console.warn('loadDatabases failed', err);
    }
  }

  async function switchDatabase(name) {
    try {
      state.databases = await postJson('/api/databases/select', { database: name });
      renderDatabaseSelect();
      await Promise.allSettled([loadMeta(), loadJobs()]);
      if (state.meta) {
        fillSelect($('#disc-scope'), scopeOptions(), $('#disc-scope')?.value || 'hu');
        renderDiscGenres();
        renderPresets();
      }
      toast(t('databaseSwitched', { name: state.databases.active?.name || name }), 'ok');
    } catch (err) {
      toast(t('databaseSwitchFailed', { error: err.message }), 'error');
    }
  }

  async function createDatabase(event) {
    event.preventDefault();
    const name = ($('#db-create-name')?.value || '').trim();
    if (!name) {
      toast(t('dbNameRequired'), 'error');
      return;
    }
    const body = {
      name,
      activate: true,
      chart_name: ($('#db-create-chart')?.value || '').trim() || null,
      chart_date: ($('#db-create-chart-date')?.value || '').trim() || null,
    };
    try {
      state.databases = await postJson('/api/databases', body);
      $('#db-create-form').reset();
      renderDatabaseSelect();
      await Promise.allSettled([loadMeta(), loadJobs()]);
      if (state.meta) {
        fillSelect($('#disc-scope'), scopeOptions(), $('#disc-scope')?.value || 'hu');
        renderDiscGenres();
        renderPresets();
      }
      toast(t('dbCreated', { name }), 'ok');
    } catch (err) {
      toast(t('dbCreateFailed', { error: err.message }), 'error');
    }
  }

  async function renameDatabase(name) {
    const next = window.prompt(t('dbRenamePrompt', { name }), name);
    if (!next || next.trim() === name) return;
    try {
      state.databases = await postJson('/api/databases/rename', { name, new_name: next.trim() });
      renderDatabaseSelect();
      await loadJobs();
      toast(t('dbRenamed', { name: next.trim() }), 'ok');
    } catch (err) {
      toast(t('dbRenameFailed', { error: err.message }), 'error');
    }
  }

  function deleteDatabase(name) {
    // Two-step confirmation: the file is archived, not unlinked, but a
    // catalog with its songs should never disappear on a stray click.
    const typed = window.prompt(t('dbDeletePrompt', { name }));
    if (typed === null) return;
    if (String(typed).trim() !== name) {
      toast(t('dbDeleteMismatch'), 'error');
      return;
    }
    return (async () => {
      try {
        const result = await postJson('/api/databases/delete', { name });
        state.databases = result.databases;
        renderDatabaseSelect();
        await Promise.allSettled([loadMeta(), loadJobs()]);
        toast(t('dbDeleted', { name, folder: result.archived_in || '' }), 'ok');
      } catch (err) {
        toast(t('dbDeleteFailed', { error: err.message }), 'error');
      }
    })();
  }

  async function exportDatabase(name) {
    const status = $('#db-io-status');
    if (status) status.textContent = t('dbExportStarted', { name });
    try {
      const response = await fetch(`/api/databases/export?name=${encodeURIComponent(name)}`);
      if (!response.ok) {
        let message = `HTTP ${response.status}`;
        try {
          const data = await response.json();
          if (data.detail) message = data.detail;
        } catch {
          /* not JSON */
        }
        throw new Error(message);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${name}.db`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 2000);
      if (status) status.textContent = '';
    } catch (err) {
      toast(t('dbExportFailed', { error: err.message }), 'error');
      if (status) status.textContent = '';
    }
  }

  function readFileAsBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || '');
        resolve(result.includes(',') ? result.split(',')[1] : result);
      };
      reader.onerror = () => reject(reader.error || new Error('read failed'));
      reader.readAsDataURL(file);
    });
  }

  async function importDatabaseFile(file) {
    if (!file) {
      toast(t('dbImportPick'), 'error');
      return;
    }
    const status = $('#db-io-status');
    if (status) status.textContent = t('dbImportStarted', { file: file.name });
    try {
      const content = await readFileAsBase64(file);
      const name = file.name.replace(/\.(db|sqlite|sqlite3)$/i, '');
      state.databases = await postJson('/api/databases/import', {
        name,
        content_base64: content,
        overwrite: Boolean($('#db-import-overwrite')?.checked),
        activate: $('#db-import-activate')?.checked !== false,
      });
      state.databases = await postJson('/api/databases', body);
      $('#db-create-form').reset();
      renderDatabaseSelect();
      await Promise.allSettled([loadMeta(), loadJobs()]);
      if (state.meta) {
        fillSelect($('#disc-scope'), scopeOptions(), $('#disc-scope')?.value || 'hu');
        renderDiscGenres();
        renderPresets();
      }
      toast(t('dbImported', { name }), 'ok');
      if (status) status.textContent = '';
    } catch (err) {
      toast(t('dbImportFailed', { error: err.message }), 'error');
      if (status) status.textContent = '';
    }
  }

  function clampInt(value, min, max, fallback) {
    const num = parseInt(value, 10);
    if (!Number.isFinite(num)) return fallback;
    return Math.min(max, Math.max(min, num));
  }

  function formatDate(iso) {
    if (!iso) return '—';
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return String(iso);
    return date.toLocaleString(state.lang === 'hu' ? 'hu-HU' : 'en-GB', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  }

  function jobTitle(kind) {
    const key = `job${String(kind || '')
      .split('_')
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join('')}`;
    return t(key);
  }

  function jobStatusLabel(status) {
    const key = {
      queued: 'statusQueued',
      running: 'statusRunning',
      pausing: 'statusPausing',
      paused: 'statusPaused',
      cancelling: 'statusCancelling',
      cancelled: 'statusCancelled',
      done: 'statusDone',
      error: 'statusError',
    }[status];
    return key ? t(key) : status;
  }

  function agoLabel(iso) {
    if (!iso) return '';
    const then = Date.parse(iso);
    if (Number.isNaN(then)) return '';
    const seconds = Math.max(0, Math.round((Date.now() - then) / 1000));
    if (seconds < 5) return t('agoNow');
    if (seconds < 60) return t('agoSeconds', { n: seconds });
    return t('agoMinutes', { n: Math.floor(seconds / 60) });
  }

  const JOB_ACTIONS = {
    queued: ['prioritize', 'pause', 'cancel'],
    paused: ['resume', 'cancel'],
    pausing: [],
    running: ['pause', 'cancel'],
    cancelling: [],
    done: ['prioritize'],
    error: ['prioritize'],
    cancelled: ['prioritize'],
  };

  function jobActions(job) {
    const actions = JOB_ACTIONS[job.status] ? JOB_ACTIONS[job.status] : [];
    return actions
      .map(
        (action) =>
          `<button type="button" class="btn sm ghost" data-job-action="${action}" data-job="${esc(
            job.id
          )}" title="${esc(t(`jobAction_${action}`))}">${esc(t(`jobAction_${action}`))}</button>`
      )
      .join('');
  }

  async function loadJobSettings() {
    try {
      const settings = await api('/api/jobs/settings');
      const select = $('#jobs-max-parallel');
      if (select) select.value = String(settings.max_parallel);
      const workers = $('#jobs-workers');
      if (workers) {
        workers.textContent = t('jobsWorkers', {
          n: settings.workers,
          running: settings.running,
        });
      }
    } catch (err) {
      console.warn('job settings failed', err);
    }
  }

  async function saveJobSettings(value) {
    try {
      await postJson('/api/jobs/settings', { max_parallel: Number(value) });
      await loadJobSettings();
      toast(t('jobsParallelSaved', { n: value }), 'ok');
    } catch (err) {
      toast(t('jobActionFailed', { error: err.message }), 'error');
    }
  }

  async function controlJob(jobId, action) {
    try {
      await postJson(`/api/jobs/${jobId}/control`, { action });
      await loadJobs();
      toast(t(`jobActionDone_${action}`), 'ok');
    } catch (err) {
      toast(t('jobActionFailed', { error: err.message }), 'error');
    }
  }

  function jobStatusClass(status) {
    return (
      {
        queued: 'muted',
        running: 'info',
        done: 'ok',
        error: 'danger',
      }[status] || 'muted'
    );
  }

  function refreshAll() {
    // The scrape page has no catalog view: refresh the job list and the
    // database facts after a finished job.
    return Promise.allSettled([loadDatabases(), loadJobs()]);
  }

  function jobSummary(job) {
    const p = job.params || {};
    if (job.kind === 'preset') return p.preset ? ` · ${p.preset}` : '';
    if (job.kind === 'discover') {
      const parts = [p.query, p.artist, p.track, p.playlist, p.playlist_id].filter(Boolean);
      const text = parts.join(' · ');
      return text ? ` · ${text.length > 56 ? `${text.slice(0, 56)}…` : text}` : '';
    }
    if (job.kind === 'enrich') {
      const bits = [];
      if (p.scope) bits.push(scopeLabel(p.scope));
      if (p.limit) bits.push(`max ${p.limit}`);
      return bits.length ? ` · ${bits.join(' · ')}` : '';
    }
    if (job.kind === 'check_audio' && p.limit) return ` · max ${p.limit}`;
    if (job.kind === 'global_sync') return p.database ? ` · ${p.database}` : '';
    if (job.kind === 'deezer_gaps' || job.kind === 'source_check') {
      const bits = [p.provider === 'musicbrainz' ? 'MusicBrainz' : p.provider === 'discogs' ? 'Discogs' : 'Deezer'];
      if (p.database) bits.push(p.database);
      return ` · ${bits.join(' · ')}`;
    }
    return '';
  }

  function applyJobs(items, { notify = false } = {}) {
    const prev = new Map(state.jobs.map((job) => [job.id, job.status]));
    state.jobs = items || [];
    let shouldRefresh = false;
    for (const job of state.jobs) {
      const before = prev.get(job.id);
      if (
        notify &&
        (before === 'queued' || before === 'running') &&
        (job.status === 'done' || job.status === 'error')
      ) {
        if (job.status === 'done') {
          toast(t('jobFinished', { job: jobTitle(job.kind), message: job.message || '' }), 'ok');
        } else {
          toast(
            t('jobFailed', { job: jobTitle(job.kind), error: job.error || job.message || '' }),
            'error'
          );
        }
        shouldRefresh = true;
      }
    }
    renderJobsList();
    if (state.activeJobId) {
      const job = state.jobs.find((item) => item.id === state.activeJobId);
      if (job) renderActiveJob(job);
      else {
        $('#job-panel').hidden = true;
        state.activeJobId = null;
      }
    }
    updateJobsBadge();
    const hasActive = state.jobs.some((job) =>
      ['queued', 'running', 'pausing', 'paused', 'cancelling'].includes(job.status)
    );
    if (hasActive) startPolling();
    else stopPolling();
    if (shouldRefresh) {
      refreshAll();
      // Database metadata may have changed (e.g. a global sync recorded clips).
      loadDatabases();
    }
  }

  function updateJobsBadge() {
    const badge = $('#jobs-badge');
    if (!badge) return;
    const active = state.jobs.filter((job) => job.status === 'queued' || job.status === 'running').length;
    if (active > 0) {
      badge.hidden = false;
      badge.className = 'badge info';
      badge.textContent = t('jobsBadge', { n: active });
    } else {
      badge.hidden = true;
    }
  }

  async function loadJobs() {
    try {
      const data = await api('/api/jobs');
      applyJobs(data.items || [], { notify: false });
    } catch (err) {
      console.warn('loadJobs failed', err);
    }
  }

  async function pollJobs() {
    try {
      const data = await api('/api/jobs');
      applyJobs(data.items || [], { notify: true });
    } catch (err) {
      console.warn('pollJobs failed', err);
    }
  }

  function startPolling() {
    if (state.jobPoll) return;
    state.jobPoll = window.setInterval(pollJobs, 1300);
  }

  function stopPolling() {
    if (state.jobPoll) {
      window.clearInterval(state.jobPoll);
      state.jobPoll = null;
    }
  }

  function renderJobsList() {
    const box = $('#jobs-list');
    if (!box) return;
    if (!state.jobs.length) {
      box.innerHTML = `<p class="empty">${esc(t('noJobs'))}</p>`;
      return;
    }
    box.innerHTML = state.jobs
      .slice(0, 12)
      .map((job) => {
        const selected = job.id === state.activeJobId ? ' selected' : '';
        const progress =
          job.total > 0 ? ` · ${job.done || 0}/${job.total}` : '';
        const refreshed =
          job.status === 'running' && job.last_progress_at
            ? ` · ${esc(t('jobLastReport', { ago: agoLabel(job.last_progress_at) }))}`
            : '';
        return `
          <div class="job-row${selected}" data-job-id="${esc(job.id)}">
            <span class="job-row-top">
              <button type="button" class="job-open" data-job-open="${esc(job.id)}">
                ${esc(jobTitle(job.kind))}${esc(jobSummary(job))}
              </button>
              <span class="badge ${jobStatusClass(job.status)}">${esc(jobStatusLabel(job.status))}${esc(progress)}</span>
            </span>
            <span class="job-row-sub">${esc(job.message || '')}${refreshed}</span>
            ${
              job.status === 'paused' || job.status === 'pausing' || job.status === 'running'
                ? `<span class="job-row-sub">${esc(
                    t('jobProgressDetail', {
                      done: job.done || 0,
                      total: job.total || 0,
                      last: job.last_progress_at ? agoLabel(job.last_progress_at) : '—',
                    })
                  )}</span>`
                : ''
            }
            <span class="job-actions">${jobActions(job)}</span>
          </div>`;
      })
      .join('');
  }

  function renderActiveJob(job) {
    const panel = $('#job-panel');
    if (!panel) return;
    panel.hidden = false;
    $('#job-title').textContent = `${jobTitle(job.kind)}${jobSummary(job)}`;
    const badge = $('#job-status');
    badge.textContent = jobStatusLabel(job.status);
    badge.className = `badge ${jobStatusClass(job.status)}`;

    const bar = $('#job-progress-bar');
    const fill = $('#job-progress-fill');
    let pct = 0;
    if (job.total > 0) {
      pct = Math.min(100, Math.round((job.done / job.total) * 100));
    } else if (job.status === 'done') {
      pct = 100;
    }
    fill.style.width = `${pct}%`;
    bar.classList.toggle(
      'indeterminate',
      job.total === 0 && (job.status === 'queued' || job.status === 'running')
    );
    bar.setAttribute('aria-valuenow', String(pct));
    $('#job-message').textContent = job.message || '';

    const logEl = $('#job-log');
    const lines = [...(job.log || [])];
    if (job.error) lines.push(job.error);
    logEl.textContent = lines.join('\n');
    logEl.classList.toggle('collapsed', state.logCollapsed);
    if (!state.logCollapsed) logEl.scrollTop = logEl.scrollHeight;
    const toggle = $('#job-toggle-logs');
    toggle.textContent = state.logCollapsed ? t('showLog') : t('hideLog');
    toggle.setAttribute('aria-expanded', String(!state.logCollapsed));
  }

  function setActiveJob(jobId) {
    state.activeJobId = jobId;
    const job = state.jobs.find((item) => item.id === jobId);
    if (job) renderActiveJob(job);
    renderJobsList();
    startPolling();
  }

  async function enqueue(requestFn) {
    try {
      const job = await requestFn();
      state.jobs = [job, ...state.jobs.filter((item) => item.id !== job.id)];
      state.activeJobId = job.id;
      renderJobsList();
      renderActiveJob(job);
      updateJobsBadge();
      startPolling();
      return job;
    } catch (err) {
      toast(err.message, 'error');
      return null;
    }
  }

  function safeScrollTo(selector) {
    const el = $(selector);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function renderPresets() {
    const box = $('#presets');
    if (!box) return;
    const presets = state.meta?.presets || [];
    if (!presets.length) {
      box.innerHTML = `<p class="empty">${esc(t('noPresets'))}</p>`;
      return;
    }
    box.innerHTML = presets
      .map(
        (preset) => `
        <button type="button" class="preset-btn" data-preset="${esc(preset.name)}" title="${esc(t('presetRun'))}">
          <strong>${esc(preset.name)}</strong>
          ${preset.description ? `<span>${esc(preset.description)}</span>` : ''}
          <span class="preset-meta">${esc(scopeLabel(preset.scope))} · ${esc(
            t('presetQueries', { n: (preset.playlist_queries || []).length })
          )}</span>
        </button>`
      )
      .join('');
  }

  function updateDiscoverFields() {
    const mode = $('#disc-mode').value;
    $$('#discover-form [data-modes]').forEach((el) => {
      el.hidden = !el.dataset.modes.split(' ').includes(mode);
    });
  }

  // ---------------------------------------------------------------------
  // Discovery

  function buildDiscoverBody() {
    const mode = $('#disc-mode').value;
    const scope = $('#disc-scope').value || 'hu';
    const limit = clampInt($('#disc-limit').value, 1, 100, 25);
    const maxPlaylists = clampInt($('#disc-max-playlists').value, 1, 5, 1);
    const body = {
      mode,
      scope,
      genres: [...state.discGenres],
      limit,
      max_playlists: maxPlaylists,
      refresh: $('#disc-refresh').checked,
      database: state.databases?.active?.name || null,
    };
    if (mode === 'tracks') {
      const query = $('#disc-query').value.trim();
      const artist = $('#disc-artist').value.trim();
      const track = $('#disc-track').value.trim();
      if (!query && !artist && !track) {
        toast(t('msgEnterSearch'), 'error');
        return null;
      }
      body.query = query || null;
      body.artist = artist || null;
      body.track = track || null;
    } else if (mode === 'artist') {
      const artist = $('#disc-artist').value.trim();
      if (!artist) {
        toast(t('msgEnterArtist'), 'error');
        return null;
      }
      body.artist = artist;
    } else if (mode === 'playlist') {
      const playlist = $('#disc-playlist').value.trim();
      if (!playlist) {
        toast(t('msgEnterPlaylist'), 'error');
        return null;
      }
      body.playlist = playlist;
    } else if (mode === 'playlist_id') {
      const playlistId = $('#disc-playlist-id').value.trim();
      if (!playlistId) {
        toast(t('msgEnterPlaylistId'), 'error');
        return null;
      }
      body.playlist_id = playlistId;
    }
    return body;
  }

  async function startDiscover(body) {
    if (!body) return;
    const job = await enqueue(() => postJson('/api/discover', body));
    if (job) {
      toast(t('discoverStarted'), 'ok');
      safeScrollTo('#job-panel');
    }
  }

  async function startPreset(name) {
    const job = await enqueue(() =>
      postJson('/api/presets/run', {
        preset: name,
        database: state.databases?.active?.name || null,
      })
    );
    if (job) {
      toast(t('presetStarted', { name }), 'ok');
      safeScrollTo('#job-panel');
    }
  }

  function resetDiscoverForm() {
    $('#disc-mode').value = 'tracks';
    updateDiscoverFields();
    $('#disc-query').value = '';
    $('#disc-artist').value = '';
    $('#disc-track').value = '';
    $('#disc-playlist').value = '';
    $('#disc-playlist-id').value = '';
    $('#disc-limit').value = '25';
    $('#disc-max-playlists').value = '1';
    $('#disc-refresh').checked = false;
    const scope = $('#disc-scope');
    if (scope) scope.value = 'hu';
    state.discGenres.clear();
    renderDiscGenres();
  }


  // ---------------------------------------------------------------------
  // Boot

  function bindEvents() {
    $('#lang-toggle').addEventListener('click', () => {
      state.lang = state.lang === 'en' ? 'hu' : 'en';
      safeSet('slagersor.lang', state.lang);
      applyStaticI18n();
      fillSelect($('#disc-scope'), scopeOptions(), $('#disc-scope')?.value || 'hu');
      renderDiscGenres();
      renderPresets();
      renderDatabaseSelect();
      renderJobsList();
      if (state.activeJobId) {
        const job = state.jobs.find((item) => item.id === state.activeJobId);
        if (job) renderActiveJob(job);
      }
    });
    $('#refresh-all').addEventListener('click', async () => {
      await Promise.allSettled([loadMeta(), loadDatabases(), loadJobs()]);
    });

    // Database management
    $('#db-manage-toggle').addEventListener('click', () => {
      const panel = $('#db-manage');
      if (!panel) return;
      panel.hidden = !panel.hidden;
      $('#db-manage-toggle').setAttribute('aria-expanded', String(!panel.hidden));
      if (!panel.hidden) loadDatabases();
    });
    $('#db-create-form').addEventListener('submit', createDatabase);
    $('#db-import-btn').addEventListener('click', () => $('#db-import-file')?.click());
    $('#db-export-btn').addEventListener('click', () => {
      const active = state.databases?.active;
      if (active) exportDatabase(active.name);
    });
    $('#db-import-file').addEventListener('change', async (event) => {
      const file = event.target.files?.[0];
      event.target.value = '';
      await importDatabaseFile(file);
    });
    $('#db-manage-list').addEventListener('click', (event) => {
      const button = event.target.closest('[data-db-action]');
      if (!button) return;
      const name = button.dataset.db;
      if (button.dataset.dbAction === 'select') switchDatabase(name);
      else if (button.dataset.dbAction === 'rename') renameDatabase(name);
      else if (button.dataset.dbAction === 'export') exportDatabase(name);
      else if (button.dataset.dbAction === 'delete') deleteDatabase(name);
    });

    // Discover form
    $('#disc-mode').addEventListener('change', updateDiscoverFields);
    $('#discover-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      await startDiscover(buildDiscoverBody());
    });
    $('#disc-reset').addEventListener('click', resetDiscoverForm);
    $('#disc-genres').addEventListener('change', (event) => {
      const input = event.target.closest('input[type="checkbox"]');
      if (!input) return;
      if (input.checked) state.discGenres.add(input.value);
      else state.discGenres.delete(input.value);
    });
    $('#presets').addEventListener('click', (event) => {
      const btn = event.target.closest('[data-preset]');
      if (btn) startPreset(btn.dataset.preset);
    });

    // Jobs
    $('#jobs-max-parallel').addEventListener('change', (event) =>
      saveJobSettings(event.target.value)
    );
    $('#jobs-list').addEventListener('click', (event) => {
      const action = event.target.closest('[data-job-action]');
      if (action) {
        controlJob(action.dataset.job, action.dataset.jobAction);
        return;
      }
      const open = event.target.closest('[data-job-open]');
      if (open) setActiveJob(open.dataset.jobOpen);
    });
    $('#job-toggle-logs').addEventListener('click', () => {
      state.logCollapsed = !state.logCollapsed;
      const logEl = $('#job-log');
      if (logEl) logEl.classList.toggle('collapsed', state.logCollapsed);
      const toggle = $('#job-toggle-logs');
      toggle.textContent = state.logCollapsed ? t('showLog') : t('hideLog');
      toggle.setAttribute('aria-expanded', String(!state.logCollapsed));
    });
  }

  async function init() {
    applyStaticI18n();
    bindEvents();
    updateDiscoverFields();
    await loadMeta();
    if (state.meta) {
      fillSelect($('#disc-scope'), scopeOptions(), 'hu');
      renderDiscGenres();
      renderPresets();
    }
    applyStaticI18n();
    await loadDatabases();
    loadJobs();
    loadJobSettings();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
