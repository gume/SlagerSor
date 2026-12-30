/* SlágerSor collection console — vanilla JS, no build step. */
(() => {
  'use strict';

  const I18N = {
    en: {
      brandSub: 'Collection console',
      tagline: 'Discover, verify and organize songs that stream straight from Deezer.',
      exportCsv: 'Export CSV',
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
      scrapeNav: '⌕ Scrape',
      scrapeFromConsole: 'Scrape songs from Deezer →',
      dbManageHint:
        'Every .db file in the data/databases folder is listed automatically. Charts are converted outside the admin page; here you only create, rename, export or import the SQLite files.',
      dbCreateTitle: 'New database',
      dbName: 'Database name',
      dbChartName: 'Chart name (optional)',
      dbChartDate: 'Chart date',
      dbCreateHint:
        'One chart per database (or none). The new database becomes selected and imports go straight into it.',
      dbCreate: 'Create & select',
      tableIoTitle: 'Song table (batch review)',
      tableIoHint:
        'Plain CSV/JSON of the songs: id, artist, title, year, date, status, lock, scope, genres, chart placements. Edit it outside the console and import the same file back: rows are matched by id (then artist+title); empty cells mean no change; year/status changes are locked as manual decisions.',
      tableExportCsv: 'Export CSV',
      tableExportJson: 'Export JSON',
      tableImport: 'Import edited CSV/JSON…',
      tableImportDry: 'Only check (show what would change, save nothing)',
      tableImportPick: 'Choose the exported CSV or JSON file to import.',
      tableImportRunning: 'Reading the file…',
      tableImportSummary:
        '{rows} rows: {updated} updated, {unchanged} unchanged, {notFound} not found, {invalid} invalid',
      tableImportDryResult: 'Check only: nothing was saved.',
      tableImportDone: 'Song table imported',
      tableImportFailed: 'Import failed: {error}',
      tableImportRow: 'line',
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
      linkScanRunning: 'Re-scanning {provider} links…',
      linkScanDone: '{provider}: {missing} missing ({already} already tried, {clipOnly} with only a local clip)',
      linkRepairQueuedNamed: '{provider}: full repair queued ({job}) — follow it under Background jobs',
      linkRepairDoneDetailed: '{provider}: {linked} linked, {failed} still missing ({attempted} tried)',
      linkNothingToRepair: 'Nothing to retry: every song already has a {provider} link.',
      linkRetryable: '{n} song(s) can still be retried (not searched yet)',
      linkAllTried: 'Every missing song was already searched ({n}); use the song dialog to retry one',
      linkSample: 'Missing (first {n}): {list}',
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
      secondSourceTitle: 'External source',
      secondSourceHint2:
        'Any external reference that can corroborate the year (Wikipedia, Discogs, label discography, a book…). It is stored as an auditable evidence row; only a manual override can make the year playable.',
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
      clipStoredVideo: 'Stored video:',
      clipStoredOffset: 'offset {value}s · {length}s',
      clipRedownloadBtn: 'Re-download this clip',
      clipRedownloadQueued: 'Clip re-download queued ({job})',
      clipRedownloadFailed: 'Clip re-download failed: {error}',
      clipsTitle: 'Audio clips',
      clipsHint:
        'Clips are stored as data/clips/<song id>.m4a (the id, not a position: renaming a database keeps them). The chosen YouTube video and its 30 s offset are stored in the database; a missing file can be downloaded again from them.',
      clipsScan: 'Check clips',
      clipsRedownload: 'Re-download missing clips',
      clipsSummary: '{total} stored clip videos · {withFile} have the audio file · {missing} missing',
      clipsToolsMissing: 'Missing tools: {tools} (install ffmpeg/yt-dlp on the server)',
      clipsRedownloadQueued: 'Clip re-download queued ({job})',
      deezerSearchBtn: 'Search Deezer (identify first)',
      deezerSearchFullBtn: 'Search Deezer only',
      deezerSearchRunning: 'Searching Deezer for this song…',
      deezerSearchFound: '{title}: linked to Deezer track {deezer} ({match})',
      deezerSearchNone: 'No playable Deezer track found for this song. {error}',
      deezerSearchFailed: 'Deezer search failed: {error}',
      clipSearchTip: 'Search YouTube for candidate videos (nothing is downloaded yet).',
      clipBuildTip: 'Download the chosen video and cut a ~30 s audio clip on the server.',
      clipDeleteTip: 'Delete the recorded audio clip of this song.',
      clipPlayTip: 'Play the recorded audio clip.',
      clipRedownloadTip: 'Download this clip again from the stored video id and offset.',
      deezerSearchBtnTip: 'Identify first (Discogs/LLM spelling), then search Deezer with fallback spellings.',
      deezerSearchFullTip: 'Search Deezer with the fallback spellings (punctuation removed, accents folded, loose title).',
      mbRepairTip: 'Search MusicBrainz for this song with fallback spellings and store the recording.',
      discogsRepairTip: 'Look up this song’s Discogs release (identification only).',
      mbEnrichTip: 'Queue a fresh MusicBrainz check for this song (it appears under Background jobs).',
      discogsEnrichTip: 'Queue a fresh Discogs cross-check for this song.',
      identifyTip: 'Identify the song via Discogs → LLM; a found year is applied and locked.',
      identifyVideoTip: 'Identify the song and also find a YouTube video for the clip.',
      deezerNoTrackTip: 'No Deezer track is linked. Use “Search Deezer” to look for one.',
      linkRescanTip: 'Recount linked/missing songs without searching again.',
      linkRepairTip: 'Try to link the next missing songs right now and report the result.',
      linkRepairAllTip: 'Queue a background job that retries every song missing this link.',
      clipsScanTip: 'List songs whose stored YouTube clip has no audio file on the server.',
      clipsRedownloadTip: 'Re-download the missing clips from their stored video ids and offsets.',
      tableImportTip: 'Apply an edited CSV/JSON export: changed cells are written, empty cells are left alone.',
      dbExportTip: 'Download the selected database as a whole .db file.',
      dbImportTip: 'Upload a .db file as a new (or replaced) catalog.',
      dbCreateTip: 'Create the named SQLite catalog and select it.',
      globalSyncTip: 'Copy the selected database’s songs into the shared global song database.',
      globalCheckTip: 'Compare the selected database with the global song database.',
      enrichTip: 'Look up the chosen songs in MusicBrainz/Discogs in the background.',
      verifyTip: 'Recompute each song’s year and status from the evidence already collected.',
      playAudioTip: 'Play the song in the console player.',
      playDeezerTip: 'Play the Deezer preview of this song.',
      refreshPreviewTip: 'Fetch a fresh Deezer preview URL (the old one expires).',
      checkPreviewTip: 'Check whether the Deezer preview still plays.',
      jobLogTip: 'Show or hide the live log of the running job.',
      saveOverrideTip: 'Save the year and lock it as a manual decision.',
      unlockTip: 'Unlock the manual year so automatic verification can recompute it.',
      ssSaveTip: 'Store the cited external source as evidence for this song.',
      clipMissingFile: 'The stored clip file is missing on this server — open the song and press “Re-download this clip”.',
      clipRedownloadBadge: 'clip ↻',
      clipCandidateBadgeTitle: 'A YouTube video is chosen but the audio clip is not downloaded yet',
      clipSourceTip: 'The audio clip is stored on the server (green). “clip?” means a video is chosen but not downloaded, “clip ↻” means the file is missing.',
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
      statusPausing: 'pausing',
      statusPaused: 'paused',
      statusCancelling: 'cancelling',
      statusCancelled: 'cancelled',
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
      secMusicBrainz: 'MusicBrainz',
      secMusicBrainzHint:
        'The recording MusicBrainz matched to this song (the primary year source) and the year/release evidence it supplied. Repair now searches with fallback spellings and stores a recording link.',
      secDiscogs: 'Discogs',
      secDiscogsHint:
        'Discogs releases found for this song. They identify the release and cross-check the year, but never set a year on their own.',
      linked: 'linked',
      linkMissingGeneric: 'no link yet',
      identityKindYear: 'year evidence',
      identityKindIdentification: 'identification',
      identityEmpty: 'No data yet — run the repair or the metadata fetch.',
      linkRepairNow: 'Repair now',
      mbEnrichBtn: 'Re-fetch from MusicBrainz',
      discogsEnrichBtn: 'Re-fetch from Discogs',
      mbEnrichDone: 'MusicBrainz enrichment finished',
      discogsEnrichDone: 'Discogs enrichment finished',
      mbEnrichFailed: 'MusicBrainz enrichment failed: {error}',
      discogsEnrichFailed: 'Discogs enrichment failed: {error}',
      linkRepairRunning: 'Searching…',
      linkRepairLinkedOne: 'Linked: {title}',
      linkRepairNoMatch: 'No match found for this song (the result is remembered, so a rerun skips it).',
      linkRepairFailedOne: 'Repair failed: {error}',
      mbEnrichRunning: 'Queueing a MusicBrainz re-check…',
      mbEnrichQueued: 'MusicBrainz re-check queued (see Background jobs)',
      discogsEnrichRunning: 'Queueing a Discogs re-check…',
      discogsEnrichQueued: 'Discogs re-check queued (see Background jobs)',
      linkRepairNotConfigured: '{provider} is not configured (check the token in .env).',
      linkRepairNothing: 'Nothing to repair: every song already has a link for this source.',
      linkRepairOther: 'The opened song is already linked; repaired another one: {title}',
      linkRepairNextHint: 'Repair now fixes the first song missing this link — open the song you want to fix (use the link filter to list them).',
      identifyWithVideo: 'Identify + find a YouTube video',
      identifyWithVideoDone: 'Identification done — year: {year}, video: {video}',
      identifySelected: 'Identify (Discogs → LLM)',
      identifyBatchStarted: 'Identifying {n} songs in the background (Discogs → LLM)',
      linkRepairLinkedIdentified: '{title}: identified — Discogs link stored, year {year}',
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
      exportCsv: 'CSV export',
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
      scrapeNav: '⌕ Gyűjtés',
      scrapeFromConsole: 'Dalok gyűjtése a Deezerről →',
      dbManageHint:
        'A data/databases mappában lévő minden .db fájl automatikusan megjelenik. A slágerlisták átalakítása az admin oldalon kívül történik; itt csak létrehozhatod, átnevezheted, exportálhatod vagy importálhatod az SQLite fájlokat.',
      dbCreateTitle: 'Új adatbázis',
      dbName: 'Adatbázis neve',
      dbChartName: 'Slágerlista neve (opcionális)',
      dbChartDate: 'Slágerlista dátuma',
      dbCreateHint:
        'Adatbázisonként egy slágerlista (vagy egy sem). Az új adatbázis lesz kiválasztva, és az importok közvetlenül ebbe kerülnek.',
      dbCreate: 'Létrehozás és kiválasztás',
      tableIoTitle: 'Dalok táblázata (tömeges átnézés)',
      tableIoHint:
        'Egyszerű CSV/JSON a dalokról: id, előadó, cím, év, dátum, státusz, zár, hatókör, műfajok, lista-helyezések. Szerkeszd a konzolon kívül, majd ugyanezt a fájlt importáld vissza: a sorokat id, majd előadó+cím alapján párosítja; az üres cella nem változtat; az év/státusz módosítás kézi döntésként zárolódik.',
      tableExportCsv: 'CSV export',
      tableExportJson: 'JSON export',
      tableImport: 'Szerkesztett CSV/JSON importálása…',
      tableImportDry: 'Csak ellenőrzés (mit változtatna, mentés nélkül)',
      tableImportPick: 'Válaszd ki az exportált CSV vagy JSON fájlt.',
      tableImportRunning: 'Fájl olvasása…',
      tableImportSummary:
        '{rows} sor: {updated} frissítve, {unchanged} változatlan, {notFound} nem található, {invalid} hibás',
      tableImportDryResult: 'Csak ellenőrzés: semmi nem mentődött.',
      tableImportDone: 'Dalok táblázata importálva',
      tableImportFailed: 'Az import sikertelen: {error}',
      tableImportRow: 'sor',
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
      linkScanRunning: '{provider}-linkek újraellenőrzése…',
      linkScanDone: '{provider}: {missing} hiányzik ({already} már próbálva, {clipOnly} csak helyi klippel)',
      linkRepairQueuedNamed: '{provider}: teljes javítás sorba állítva ({job}) — a Háttérfeladatoknál követhető',
      linkRepairDoneDetailed: '{provider}: {linked} kapcsolva, {failed} még hiányzik ({attempted} próbálkozás)',
      linkNothingToRepair: 'Nincs mit újrapróbálni: minden dalhoz tartozik {provider}-link.',
      linkRetryable: '{n} dal újrapróbálható (még nem kerestük)',
      linkAllTried: 'Minden hiányzó dalt már átkerestünk ({n}); a dal párbeszédablakában próbálható újra',
      linkSample: 'Hiányzó (első {n}): {list}',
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
      secondSourceTitle: 'Külső forrás',
      secondSourceHint2:
        'Bármilyen külső forrás, amely igazolhatja az évet (Wikipédia, Discogs, kiadói diszkográfia, könyv…). Ellenőrizhető bizonyíték-sorként tároljuk; csak a kézi felülírás teheti lejátszhatóvá az évet.',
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
      clipStoredVideo: 'Tárolt videó:',
      clipStoredOffset: 'kezdés {value} mp · {length} mp',
      clipRedownloadBtn: 'A klip újraletöltése',
      clipRedownloadQueued: 'A klip újraletöltése sorba állítva ({job})',
      clipRedownloadFailed: 'A klip újraletöltése sikertelen: {error}',
      clipsTitle: 'Hangklipes',
      clipsHint:
        'A klipek data/clips/<dal id>.m4a néven tárolódnak (az id, nem sorszám: adatbázis-átnevezéskor is megmaradnak). A kiválasztott YouTube-videó és a 30 mp-es kezdés az adatbázisban van; a hiányzó fájl ezekből újraletölthető.',
      clipsScan: 'Klipek ellenőrzése',
      clipsRedownload: 'Hiányzó klipek újraletöltése',
      clipsSummary: '{total} klippérosított videó · {withFile} rendelkezik hangfájllal · {missing} hiányzik',
      clipsToolsMissing: 'Hiányzó eszközök: {tools} (ffmpeg/yt-dlp telepítése a szerverre)',
      clipsRedownloadQueued: 'A klipek újraletöltése sorba állítva ({job})',
      deezerSearchBtn: 'Keresés a Deezeren (előbb azonosítás)',
      deezerSearchFullBtn: 'Csak Deezer-keresés',
      deezerSearchRunning: 'Deezer-keresés ehhez a dalhoz…',
      deezerSearchFound: '{title}: Deezer-dal kapcsolva: {deezer} ({match})',
      deezerSearchNone: 'Nincs lejátszható Deezer-dal ehhez. {error}',
      deezerSearchFailed: 'A Deezer-keresés sikertelen: {error}',
      clipSearchTip: 'YouTube-jelöltek keresése (letöltés még nem történik).',
      clipBuildTip: 'A kiválasztott videó letöltése és kb. 30 mp-es hangklip vágása a szerveren.',
      clipDeleteTip: 'A dal rögzített hangklipjének törlése.',
      clipPlayTip: 'A rögzített hangklip lejátszása.',
      clipRedownloadTip: 'A klip újraletöltése a tárolt videó id és kezdés alapján.',
      deezerSearchBtnTip: 'Előbb azonosítás (Discogs/LLM írásmód), majd Deezer-keresés tartalék írásmódokkal.',
      deezerSearchFullTip: 'Deezer-keresés tartalék írásmódokkal (írásjelek nélkül, ékezet nélkül, laza cím).',
      mbRepairTip: 'MusicBrainz-keresés tartalék írásmódokkal, a felvétel eltárolása.',
      discogsRepairTip: 'A dal Discogs-kiadásának megkeresése (csak azonosítás).',
      mbEnrichTip: 'Új MusicBrainz-ellenőrzés sorba állítása a dalhoz (Háttérfeladatok).',
      discogsEnrichTip: 'Új Discogs-egyeztetés sorba állítása a dalhoz.',
      identifyTip: 'A dal azonosítása Discogs → LLM úton; a talált év beállítva és zárolva.',
      identifyVideoTip: 'Azonosítás és YouTube-videó keresése is a kliphez.',
      deezerNoTrackTip: 'Nincs Deezer-dal kapcsolva. A „Keresés a Deezeren” gombbal kereshetsz.',
      linkRescanTip: 'Kapcsolt/hiányzó dalok újraszámolása újrakeresés nélkül.',
      linkRepairTip: 'A következő hiányzó linkű dalok javítása most, az eredmény kiírásával.',
      linkRepairAllTip: 'Háttérfeladat indítása, amely minden hiányzó linkű dalt újrapróbál.',
      clipsScanTip: 'Listázza, mely daloknál nincs meg a tárolt YouTube-klip hangfájlja.',
      clipsRedownloadTip: 'A hiányzó klipek újraletöltése a tárolt videó id és kezdés alapján.',
      tableImportTip: 'A szerkesztett CSV/JSON export visszaírása: a módosított cellák bekerülnek, az üresek nem.',
      dbExportTip: 'A kiválasztott adatbázis letöltése egy teljes .db fájlként.',
      dbImportTip: '.db fájl feltöltése új (vagy lecserélendő) katalógusként.',
      dbCreateTip: 'A megadott nevű SQLite-katalógus létrehozása és kiválasztása.',
      globalSyncTip: 'A kiválasztott adatbázis dalainak átmásolása a közös globális daladatbázisba.',
      globalCheckTip: 'A kiválasztott adatbázis összevetése a globális daladatbázissal.',
      enrichTip: 'A kiválasztott dalok MusicBrainz/Discogs ellenőrzése a háttérben.',
      verifyTip: 'A dalok évének és státuszának újraszámítása a már összegyűjtött bizonyítékokból.',
      playAudioTip: 'A dal lejátszása a konzol lejátszójában.',
      playDeezerTip: 'A dal Deezer-előzetesének lejátszása.',
      refreshPreviewTip: 'Új Deezer-előzetes link lekérése (a régi lejár).',
      checkPreviewTip: 'A Deezer-előzetes lejátszhatóságának ellenőrzése.',
      jobLogTip: 'A futó feladat élő naplójának megjelenítése/elrejtése.',
      saveOverrideTip: 'Az év mentése és kézi döntésként zárolása.',
      unlockTip: 'A kézi év zárolásának feloldása, hogy az automatikus ellenőrzés újraszámolhassa.',
      ssSaveTip: 'A megadott külső forrás bizonyítékként tárolása a dalhoz.',
      clipMissingFile: 'A tárolt klipfájl hiányzik a szerverről — nyisd meg a dalt, és nyomd meg az „A klip újraletöltése” gombot.',
      clipRedownloadBadge: 'klip ↻',
      clipCandidateBadgeTitle: 'YouTube-videó kiválasztva, de a hangklip még nincs letöltve',
      clipSourceTip: 'A hangklip a szerveren van (zöld). A „klip?” azt jelenti, hogy a videó ki van választva, de még nincs letöltve; a „klip ↻” azt, hogy a fájl hiányzik.',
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
      statusPausing: 'szüneteltetés…',
      statusPaused: 'szüneteltetve',
      statusCancelling: 'megszakítás…',
      statusCancelled: 'megszakítva',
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
      secMusicBrainz: 'MusicBrainz',
      secMusicBrainzHint:
        'A dalhoz párosított MusicBrainz-felvétel (az elsődleges évforrás) és a hozzá tartozó év/kiadás-bizonyíték. A Javítás most tartalék írásmódokkal is keres, és felvétel-linket tárol.',
      secDiscogs: 'Discogs',
      secDiscogsHint:
        'A dalhoz talált Discogs-kiadások. A kiadást azonosítják és egyeztetik az évet, de önmagukban soha nem állítanak be évet.',
      linked: 'kapcsolva',
      linkMissingGeneric: 'még nincs link',
      identityKindYear: 'évbizonyíték',
      identityKindIdentification: 'azonosítás',
      identityEmpty: 'Még nincs adat — futtasd a javítást vagy a metaadat-lekérést.',
      linkRepairNow: 'Javítás most',
      mbEnrichBtn: 'Újralekérés a MusicBrainzről',
      discogsEnrichBtn: 'Újralekérés a Discogsról',
      mbEnrichDone: 'MusicBrainz-ellenőrzés kész',
      discogsEnrichDone: 'Discogs-ellenőrzés kész',
      mbEnrichFailed: 'A MusicBrainz-ellenőrzés sikertelen: {error}',
      discogsEnrichFailed: 'A Discogs-ellenőrzés sikertelen: {error}',
      linkRepairRunning: 'Keresés…',
      linkRepairLinkedOne: 'Kapcsolva: {title}',
      linkRepairNoMatch: 'Ehhez a dalhoz nincs találat (az eredmény eltárolódik, így az újrafuttatás kihagyja).',
      linkRepairFailedOne: 'A javítás sikertelen: {error}',
      mbEnrichRunning: 'MusicBrainz-ellenőrzés sorba állítása…',
      mbEnrichQueued: 'MusicBrainz-ellenőrzés sorba állítva (lásd a háttérfeladatokat)',
      discogsEnrichRunning: 'Discogs-ellenőrzés sorba állítása…',
      discogsEnrichQueued: 'Discogs-ellenőrzés sorba állítva (lásd a háttérfeladatokat)',
      linkRepairNotConfigured: 'A(z) {provider} nincs beállítva (ellenőrizd a tokent a .env-ben).',
      linkRepairNothing: 'Nincs javítanivaló: minden dalhoz tartozik link ehhez a forráshoz.',
      linkRepairOther: 'A megnyitott dal már kapcsolva van; másikat javított: {title}',
      linkRepairNextHint: 'A „Javítás most” az első hiányzó linkű dalt javítja — nyisd meg a javítandó dalt (a link-szűrővel listázhatod őket).',
      identifyWithVideo: 'Azonosítás + YouTube-videó keresése',
      identifyWithVideoDone: 'Azonosítás kész — év: {year}, videó: {video}',
      identifySelected: 'Azonosítás (Discogs → LLM)',
      identifyBatchStarted: '{n} dal azonosítása a háttérben (Discogs → LLM)',
      linkRepairLinkedIdentified: '{title}: azonosítva — Discogs link eltárolva, év: {year}',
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

  const $ = (sel, root = document) => root.querySelector(sel);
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
    spec: null,
    stats: null,
    databases: null,
    linkChecks: {},
    globalStats: null,
    globalCheck: null,
    statFilters: [],
    songs: [],
    total: 0,
    page: 1,
    pages: 1,
    perPage: 25,
    selected: new Set(),
    filters: {
      q: '',
      status: '',
      scope: '',
      genre: '',
      preview: '',
      locked: '',
      link: '',
      chart_year: '',
      chart_top: '',
      sort: 'id_asc',
    },
    jobs: [],
    activeJobId: null,
    jobPoll: null,
    jobStatuses: new Map(),
    logCollapsed: false,
    enrichStatuses: new Set(['unverified', 'disputed']),
    editingId: null,
    detail: null,
    modalOpen: false,
    modalStatus: null,
    lastFocused: null,
    playerSong: null,
    audio: null,
    previewAutoRetryFor: null,
    previewRefreshInFlight: null,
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

  function setModalStatus(text, level = '') {
    state.modalStatus = text ? { text: String(text), level } : null;
    const status = $('#clip-status');
    if (!status) return;
    status.textContent = text || '';
    status.className = `hint clip-status${level ? ` ${level}` : ''}`;
  }

  function clampInt(value, min, max, fallback) {
    const num = parseInt(value, 10);
    if (!Number.isFinite(num)) return fallback;
    return Math.min(max, Math.max(min, num));
  }

  function locale() {
    return state.lang === 'hu' ? 'hu-HU' : 'en-GB';
  }

  function formatDate(iso) {
    if (!iso) return '—';
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return String(iso);
    return date.toLocaleString(locale(), {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  }

  function fmtTime(seconds) {
    const total = Math.max(0, Math.floor(Number(seconds) || 0));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  function fmtDuration(ms) {
    if (ms === null || ms === undefined) return '—';
    return fmtTime(Number(ms) / 1000);
  }

  function compactYears(years) {
    const values = Array.from(new Set((years || []).map((year) => Number(year))))
      .filter((year) => Number.isFinite(year))
      .sort((a, b) => a - b);
    if (!values.length) return '';
    const ranges = [];
    let start = values[0];
    let prev = values[0];
    for (const year of values.slice(1)) {
      if (year === prev + 1) {
        prev = year;
        continue;
      }
      ranges.push(start === prev ? String(start) : `${start}-${prev}`);
      start = prev = year;
    }
    ranges.push(start === prev ? String(start) : `${start}-${prev}`);
    return ranges.join(', ');
  }

  function genreLabel(slug) {
    const genre = (state.meta?.genres || []).find((g) => g.slug === slug);
    if (!genre) return slug;
    return state.lang === 'hu' ? genre.name_hu : genre.name_en;
  }

  function scopeLabel(value) {
    const scope = (state.meta?.scopes || []).find((s) => s.value === value);
    if (!scope) return value || '—';
    return state.lang === 'hu' ? scope.label_hu : scope.label_en;
  }

  function chartPlacementBadges(song) {
    // One chart per database: the chart name/key is on the database, so the
    // badges only need the entry's year, date and rank.
    const chartName = state.databases?.active?.chart_name || '';
    const yearPlacements = song.chart_placements || [];
    // The list API only attaches ``chart_placements`` when a chart-year filter
    // is active. Fall back to the compact ``charts`` summaries so the Chart
    // column (including the chart date/year) is always shown for the song.
    const compact = (song.charts || []).map((entry) => ({
      source: entry.source,
      year: entry.year,
      chart_date: entry.chart_date,
      rank: entry.rank,
      placement_label: entry.placement_label,
      duration_order: Boolean(entry.duration_order),
      list_position: entry.list_position,
      rank_note: entry.rank_note,
    }));
    const placements = yearPlacements.length ? yearPlacements : compact;
    if (!placements.length) return '<span class="hint">—</span>';
    const view = placements.slice(0, 3);
    const rest = placements.length - view.length;
    const html = view
      .map((placement) => {
        const year = placement.year ?? '';
        const date = placement.chart_date ? ` · ${placement.chart_date}` : '';
        const title = `${chartName ? `${chartName} · ` : ''}${year}${date}`;
        if (placement.duration_order && placement.rank === null) {
          return `<span class="chart-badge duration" title="${esc(
            `${title}: ${placement.rank_note || t('chartNoRank')}`
          )}">${esc(year)} · ${esc(
            t('chartDuration', { n: placement.list_position ?? '–' })
          )}</span>`;
        }
        return `<span class="chart-badge ranked" title="${esc(title)}">${esc(
          year
        )} · ${esc(t('chartBest', { rank: placement.rank ?? '–' }))}</span>`;
      })
      .join('');
    return `${html}${rest > 0 ? `<span class="chart-badge">+${rest}</span>` : ''}`;
  }

  // The small badge next to the preview state in the catalog:
  //   green "clip"     — the audio clip is on the server and plays;
  //   blue "clip?"     — a YouTube video is chosen, but the audio is not
  //                      downloaded yet (no file on this server);
  //   red "clip ✕"     — the last clip build failed;
  //   amber "clip ↻"   — the audio is missing at the stored path (e.g. after a
  //                      database export/import) and can be re-downloaded.
  function clipBadge(song) {
    const clip = song && song.clip;
    if (!clip) return '';
    const title = clip.video_title || clip.error || '';
    if (clip.status === 'ready' && clip.url) {
      return `<span class="badge ok" title="${esc(title)}">${esc(t('clipSource'))}</span>`;
    }
    if (clip.status === 'ready') {
      return `<span class="badge warn" title="${esc(
        `${t('clipMissingFile')} ${clip.error || ''}`
      )}">${esc(t('clipRedownloadBadge'))}</span>`;
    }
    if (clip.status === 'error') {
      return `<span class="badge danger" title="${esc(title)}">${esc(t('clipSource'))} ✕</span>`;
    }
    return `<span class="badge info" title="${esc(
      `${t('clipCandidateBadgeTitle')}${title ? ` · ${title}` : ''}`
    )}">${esc(t('clipCandidate'))}</span>`;
  }

  function statusLabel(value) {
    const status = (state.meta?.statuses || []).find((s) => s.value === value);
    if (!status) return value || '—';
    return state.lang === 'hu' ? status.label_hu : status.label_en;
  }

  function statusBadge(status) {
    return `<span class="badge status-${esc(status)}">${esc(statusLabel(status))}</span>`;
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

  function jobStatusClass(status) {
    return (
      {
        queued: 'muted',
        running: 'info',
        pausing: 'warn',
        paused: 'warn',
        cancelling: 'warn',
        cancelled: 'muted',
        done: 'ok',
        error: 'danger',
      }[status] || 'muted'
    );
  }

  function previewInfo(song) {
    if (!song) return { cls: '', label: t('previewMissing'), title: t('noPreview') };
    if (song.has_deezer_preview) {
      if (song.preview_ok === false) {
        return { cls: 'bad', label: t('previewBad'), title: t('previewBad') };
      }
      if (song.preview_ok === true) {
        return { cls: 'ok', label: t('previewOk'), title: t('previewOk') };
      }
      return { cls: '', label: t('previewUnchecked'), title: t('previewUnchecked') };
    }
    if (song.has_local_preview) {
      const title =
        (song.clip && (song.clip.video_title || song.clip.video_id)) || t('clipAudition');
      return { cls: 'ok', label: t('clipSource'), title };
    }
    return { cls: '', label: t('previewMissing'), title: t('noPreview') };
  }

  function linkBadges(song) {
    const links = song.links || {};
    return ['deezer', 'musicbrainz', 'discogs']
      .map((provider) => {
        const short = { deezer: 'D', musicbrainz: 'M', discogs: 'G' }[provider];
        const ok = Boolean(links[provider]);
        return `<span class="link-badge ${ok ? 'ok' : 'missing'}" title="${esc(
          ok ? provider : t('linkMissing', { provider })
        )}">${short}</span>`;
      })
      .join('');
  }

  function audioSource(song) {
    if (!song) return null;
    if (song.preview_url) return song.preview_url;
    if (song.stream_url) return song.stream_url;
    if (song.clip && song.clip.status === 'ready' && song.clip.url) return song.clip.url;
    return null;
  }

  function canPlay(song) {
    return Boolean(audioSource(song));
  }

  // API helpers (api/postJson/patchJson) come from fetch-helpers.js.
  const { api, postJson, patchJson } = window.SlS;

  // ---------------------------------------------------------------------
  // Static i18n / option builders

  // Long tooltips are translated through the page's own i18n.
  window.__slT = (key) => t(key);

  function applyStaticI18n() {
    document.documentElement.lang = state.lang;
    document.title = `SlágerSor – ${t('brandSub')}`;
    $$('[data-i18n]').forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    const langBtn = $('#lang-toggle');
    if (langBtn) {
      langBtn.textContent = state.lang === 'en' ? 'HU' : 'EN';
      langBtn.setAttribute('aria-label', state.lang === 'en' ? 'Váltás magyarra' : 'Switch to English');
    }
    const perPage = $('#f-per-page');
    if (perPage) {
      Array.from(perPage.options).forEach((option) => {
        option.textContent = `${option.value} / ${state.lang === 'hu' ? 'oldal' : 'page'}`;
      });
    }
    const selectPage = $('#select-page');
    if (selectPage) selectPage.setAttribute('aria-label', t('selectPage'));
    const playerSeek = $('#player-seek');
    if (playerSeek) playerSeek.setAttribute('aria-label', state.lang === 'hu' ? 'Tecker' : 'Seek');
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

  function chartTopOptions() {
    return [
      { value: '', label: t('chartAnyRank') },
      ...[3, 5, 10, 20, 50].map((value) => ({
        value: String(value),
        label: t(`chartTop${value}`),
      })),
    ];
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

  function genreOptions() {
    return (state.meta?.genres || []).map((genre) => ({
      value: genre.slug,
      label: genreLabel(genre.slug),
    }));
  }

  function scopeOptions() {
    return (state.meta?.scopes || []).map((scope) => ({
      value: scope.value,
      label: scopeLabel(scope.value),
    }));
  }

  const SECOND_SOURCES = [
    'Wikipedia',
    'Discogs',
    'MusicBrainz',
    'Wikidata',
    'AllMusic',
    'RateYourMusic',
    '45cat',
    'label discography',
    'book',
    'interview',
    'other',
  ];

  function statusOptions() {
    return (state.meta?.statuses || []).map((status) => ({
      value: status.value,
      label: statusLabel(status.value),
    }));
  }

  function rebuildMetaControls() {
    const meta = state.meta;
    if (!meta) return;

    fillSelect($('#enrich-scope'), [
      { value: '', label: t('allScopes') },
      ...scopeOptions(),
    ]);

    fillSelect($('#f-status'), [{ value: '', label: t('anyStatus') }, ...statusOptions()], state.filters.status);
    fillSelect($('#f-scope'), [{ value: '', label: t('anyScope') }, ...scopeOptions()], state.filters.scope);
    fillSelect($('#f-genre'), [{ value: '', label: t('anyGenre') }, ...genreOptions()], state.filters.genre);

    const bulkScope = $('#bulk-scope');
    fillSelect(bulkScope, scopeOptions(), bulkScope.value || 'hu');
    const bulkGenre = $('#bulk-genre');
    fillSelect(bulkGenre, genreOptions(), bulkGenre.value || '');

    const picks = $('#enrich-statuses');
    if (picks) {
      picks.innerHTML = meta.statuses
        .map(
          (status) =>
            `<label><input type="checkbox" value="${esc(status.value)}" ${
              state.enrichStatuses.has(status.value) ? 'checked' : ''
            }> ${esc(statusLabel(status.value))}</label>`
        )
        .join('');
    }

    fillSelect($('#f-chart-top'), chartTopOptions(), state.filters.chart_top);
    const chartYear = $('#f-chart-year');
    if (chartYear) {
      chartYear.value = state.filters.chart_year || '';
      chartYear.title = t('chartFilterHint');
      chartYear.placeholder = t('chartYear');
    }
  }



  // ---------------------------------------------------------------------
  // Meta / stats / runs / jobs loading

  async function loadMeta() {
    try {
      state.meta = await api('/api/meta');
    } catch (err) {
      toast(t('errorGeneric', { error: err.message }), 'error');
    }
  }

  function renderDatabaseSelect() {
    renderDatabaseManagement();
    syncTableExportLinks();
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
    const items = state.databases?.items || [];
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
      state.selected.clear();
      state.page = 1;
      state.globalCheck = null;
      state.linkChecks = {};
      renderDatabaseSelect();
      await Promise.allSettled([loadMeta(), refreshAll(), loadJobs()]);
      if (state.meta) {
        rebuildMetaControls();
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
      state.selected.clear();
      state.page = 1;
      state.linkChecks = {};
      renderDatabaseSelect();
      await Promise.allSettled([loadMeta(), refreshAll(), loadJobs()]);
      if (state.meta) {
        rebuildMetaControls();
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
      await refreshAll();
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

  function syncTableExportLinks() {
    // Both exports download the *selected* database's song table.
    for (const [id, format] of [
      ['#table-export-csv', 'csv'],
      ['#table-export-json', 'json'],
    ]) {
      const link = $(id);
      if (link) link.href = `/api/songs/table/export?format=${format}`;
    }
  }

  async function importSongTable(file) {
    if (!file) {
      toast(t('tableImportPick'), 'error');
      return;
    }
    const box = $('#table-import-report');
    if (box) box.innerHTML = `<p class="hint">${esc(t('tableImportRunning'))}</p>`;
    try {
      const content = await file.text();
      const format = /\.json$/i.test(file.name) ? 'json' : 'csv';
      const report = await postJson('/api/songs/table/import', {
        content,
        format,
        dry_run: Boolean($('#table-import-dry')?.checked),
      });
      renderTableImportReport(report);
      if (!report.dry_run && report.updated) {
        await Promise.allSettled([loadSongs(), loadStats(), loadLinkChecks(), loadDatabases()]);
      }
    } catch (err) {
      if (box) box.innerHTML = `<p class="hint">${esc(t('tableImportFailed', { error: err.message }))}</p>`;
      toast(t('tableImportFailed', { error: err.message }), 'error');
    }
  }

  function renderTableImportReport(report) {
    const box = $('#table-import-report');
    if (!box) return;
    const rows = [
      t('tableImportSummary', {
        rows: report.rows || 0,
        updated: report.updated || 0,
        unchanged: report.unchanged || 0,
        notFound: (report.not_found || []).length,
        invalid: (report.invalid || []).length,
      }),
    ];
    if (report.dry_run) rows.push(t('tableImportDryResult'));
    (report.changes || []).slice(0, 15).forEach((change) => {
      const renamed =
        change.fields.includes('title') || change.fields.includes('artist')
          ? ` (${change.old_artist ?? ''} — ${change.old_title ?? ''} → ${change.artist} — ${change.title})`
          : '';
      rows.push(
        `✔ #${change.id} ${change.artist} — ${change.title}: ${change.fields.join(', ')}${
          change.fields.includes('year')
            ? ` (${change.year ?? '–'} → ${change.new_year ?? '–'})`
            : ''
        }${renamed}`
      );
    });
    (report.not_found || []).slice(0, 10).forEach((item) => {
      rows.push(`? ${t('tableImportRow')} ${item.line}: ${item.artist} — ${item.title}`);
    });
    (report.invalid || []).slice(0, 10).forEach((item) => {
      rows.push(`⚠ ${t('tableImportRow')} ${item.line}: ${item.error}`);
    });
    box.innerHTML = rows
      .map((row, index) =>
        index === 0
          ? `<div class="chart-summary-row lead">${esc(row)}</div>`
          : `<div class="chart-summary-row">${esc(row)}</div>`
      )
      .join('');
    toast(report.dry_run ? t('tableImportDryResult') : t('tableImportDone'), 'ok');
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
      state.linkChecks = {};
      renderDatabaseSelect();
      await Promise.allSettled([loadMeta(), refreshAll(), loadJobs()]);
      if (state.meta) {
        rebuildMetaControls();
              }
      toast(t('dbImported', { name }), 'ok');
      if (status) status.textContent = '';
    } catch (err) {
      toast(t('dbImportFailed', { error: err.message }), 'error');
      if (status) status.textContent = '';
    }
  }

  // ---------------------------------------------------------------------
  // Missing links per source (Deezer / MusicBrainz / Discogs)

  const LINK_PROVIDERS = ['deezer', 'musicbrainz', 'discogs'];

  async function loadLinkChecks() {
    const active = state.databases?.active;
    if (!active) return;
    await Promise.allSettled(
      LINK_PROVIDERS.map(async (provider) => {
        try {
          state.linkChecks[provider] = await api(
            `/api/links/${provider}?database=${encodeURIComponent(active.name)}`
          );
        } catch (err) {
          console.warn(`link check ${provider} failed`, err);
        }
        renderLinkSection(provider);
      })
    );
  }

  function renderLinkSection(provider) {
    const box = $(`#links-summary-${provider}`);
    if (!box) return;
    const report = state.linkChecks[provider];
    if (!report) {
      box.innerHTML = `<p class="hint">${esc(t('loading'))}</p>`;
      return;
    }
    const names = { deezer: 'Deezer', musicbrainz: 'MusicBrainz', discogs: 'Discogs' };
    const rows = [];
    rows.push(
      t('linkSummary', {
        linked: report.linked || 0,
        total: report.total || 0,
        missing: report.missing || 0,
        clipOnly: report.clip_only || 0,
        noYear: report.no_year || 0,
      })
    );
    if (!report.configured) rows.push(`⚠ ${t('linkNotConfigured')}`);
    if (provider === 'deezer' && report.missing) {
      // The repair skips songs already searched without a Deezer hit.
      const retryable = Math.max(0, (report.missing || 0) - (report.already_checked || 0));
      rows.push(
        retryable
          ? t('linkRetryable', { n: retryable })
          : t('linkAllTried', { n: report.already_checked || 0 })
      );
    }
    const sample = (report.missing_rows || []).slice(0, 8);
    if (sample.length) {
      rows.push(
        t('linkSample', {
          n: sample.length,
          list: sample.map((row) => `${row.artist} — ${row.title}`).join(' · '),
        })
      );
    }
    const html = rows
      .map(
        (row, index) =>
          `<div class="chart-summary-row${index === 0 ? ' lead' : ''}">${esc(
            index === 0 ? `${names[provider]} · ${row}` : row
          )}</div>`
      )
      .join('');
    box.innerHTML = html;
    const card = box.closest('.source-card');
    if (card) card.classList.toggle('not-configured', !report.configured);
  }

  async function runLinkAction(provider, action) {
    const limit = clampInt($(`#links-limit-${provider}`)?.value, 1, 2000, 25);
    const onlyMissingYear = Boolean($(`#links-missing-year-${provider}`)?.checked);
    const names = { deezer: 'Deezer', musicbrainz: 'MusicBrainz', discogs: 'Discogs' };
    if (action === 'rescan') {
      // Re-scans the whole catalog: say so, then report the fresh counts.
      toast(t('linkScanRunning', { provider: names[provider] }), 'ok');
      await loadLinkChecks();
      const report = state.linkChecks[provider];
      if (report) {
        toast(
          t('linkScanDone', {
            provider: names[provider],
            missing: report.missing || 0,
            already: report.already_checked || 0,
            clipOnly: report.clip_only || 0,
          }),
          'ok'
        );
        renderLinkSection(provider);
      }
      return;
    }
    if (action === 'repair-all') {
      // A full run is a background job: it shows up in the job list here.
      const job = await enqueue(() =>
        postJson(`/api/links/${provider}/repair`, { only_missing_year: onlyMissingYear })
      );
      if (job) {
        toast(t('linkRepairQueuedNamed', { provider: names[provider], job: job.id }), 'ok');
        safeScrollTo('#jobs-list');
      }
      return;
    }
    toast(t('linkRepairStarted', { provider: names[provider], n: limit }), 'ok');
    try {
      const result = await postJson(`/api/links/${provider}/repair`, {
        limit,
        only_missing_year: onlyMissingYear,
      });
      const linked = (result.linked || []).length;
      const failed = (result.failed || []).length;
      if (!result.attempted) {
        toast(
          result.configured === false
            ? t('linkRepairNotConfigured', { provider: names[provider] })
            : t('linkNothingToRepair', { provider: names[provider] }),
          'error'
        );
      } else {
        toast(
          t('linkRepairDoneDetailed', {
            provider: names[provider],
            linked,
            failed,
            attempted: result.attempted,
          }),
          linked ? 'ok' : 'error'
        );
      }
      if (failed) {
        (result.failed || []).slice(0, 3).forEach((item) => {
          toast(`${item.title}: ${item.warning || t('linkRepairNoMatch')}`, 'error');
        });
      }
    } catch (err) {
      toast(t('linkRepairFailed', { provider: names[provider], error: err.message }), 'error');
    }
    await Promise.allSettled([loadLinkChecks(), loadSongs(), loadStats()]);
  }

  async function loadGlobal() {
    try {
      state.globalStats = await api('/api/global');
      renderGlobal();
    } catch (err) {
      console.warn('loadGlobal failed', err);
    }
  }

  function renderGlobal() {
    const box = $('#global-summary');
    if (!box) return;
    const s = state.globalStats;
    const rows = [];
    if (!s) {
      rows.push(`<p class="hint">${esc(t('globalNoStats'))}</p>`);
    } else {
      rows.push(
        t('globalStats', {
          songs: s.total_songs || 0,
          enriched: s.enriched_songs || 0,
          deezer: s.songs_with_deezer || 0,
        })
      );
      rows.push(
        t('globalClips', {
          clips: s.songs_with_local_clips || 0,
          charts: s.songs_with_charts || 0,
        })
      );
      (s.local_clip_songs || []).slice(0, 12).forEach((item) => {
        const clip = (item.clips || []).find((entry) => entry.has_file) || (item.clips || [])[0] || {};
        rows.push(
          `♪ ${item.artist} — ${item.title} · ${
            clip.video_title || clip.video_id || clip.status || 'clip'
          }${item.deezer_id ? ` (Deezer ${item.deezer_id})` : ''}`
        );
      });
      const sources = s.sources || [];
      if (sources.length) {
        rows.push(
          `${t('globalSources')}: ` +
            sources
              .map(
                (item) =>
                  `${item.database}${item.chart_source ? ` (${item.chart_source})` : ''}: ${
                    item.songs
                  }`
              )
              .join(' · ')
        );
      }
    }
    if (state.globalCheck) {
      const c = state.globalCheck;
      rows.push(
        t('globalCheckResult', {
          songs: c.local_songs || 0,
          matched: c.matched_global || 0,
          dupes: c.local_duplicate_groups || 0,
          missing: c.missing_from_global || 0,
        })
      );
      (c.local_duplicates || []).slice(0, 10).forEach((group) => {
        rows.push(`⚠ ${group.key}: ${(group.labels || []).join(' | ')}`);
      });
      (c.missing_examples || []).slice(0, 10).forEach((item) => {
        rows.push(
          `? #${item.song_id}: ${item.artist} — ${item.title}${
            item.deezer_id ? ` (deezer ${item.deezer_id})` : ''
          }`
        );
      });
    }
    box.innerHTML = rows
      .map((row) =>
        row.startsWith('<p') ? row : `<div class="chart-summary-row">${esc(row)}</div>`
      )
      .join('');
  }

  async function loadClipsSummary() {
    const box = $('#clips-summary');
    if (!box) return;
    try {
      const report = await api('/api/clips/redownload/scan');
      const tools = report.tools || {};
      const rows = [
        t('clipsSummary', {
          total: report.total || 0,
          withFile: report.with_file || 0,
          missing: report.missing || 0,
        }),
      ];
      if (!tools.ffmpeg || !tools.yt_dlp) {
        rows.push(
          t('clipsToolsMissing', {
            tools: Object.keys(tools)
              .filter((name) => !tools[name])
              .join(', '),
          })
        );
      }
      (report.missing_rows || []).slice(0, 8).forEach((item) => {
        rows.push(`♪ #${item.song_id} ${item.artist} — ${item.title} · youtube:${item.video_id}`);
      });
      box.innerHTML = rows
        .map((row, index) =>
          index === 0
            ? `<div class="chart-summary-row lead">${esc(row)}</div>`
            : `<div class="chart-summary-row">${esc(row)}</div>`
        )
        .join('');
    } catch (err) {
      box.innerHTML = `<p class="hint">${esc(t('errorGeneric', { error: err.message }))}</p>`;
    }
  }

  async function queueClipRedownload() {
    try {
      const job = await postJson('/api/clips/redownload', { only_missing_clips: true });
      toast(t('clipsRedownloadQueued', { job: job.id }), 'ok');
      safeScrollTo('#jobs-list');
    } catch (err) {
      toast(t('clipRedownloadFailed', { error: err.message }), 'error');
    }
  }

  async function syncGlobal() {
    const job = await enqueue(() =>
      postJson('/api/global/sync', { database: state.databases?.active?.name || null })
    );
    if (job) {
      toast(t('globalSyncStarted'), 'ok');
      safeScrollTo('#job-panel');
    }
  }

  async function checkGlobal() {
    try {
      state.globalCheck = await postJson('/api/global/check', {});
      renderGlobal();
      toast(t('globalCheckDone'), 'ok');
      loadGlobal();
    } catch (err) {
      toast(t('globalCheckFailed', { error: err.message }), 'error');
    }
  }

  async function loadStats() {
    try {
      state.stats = await api('/api/stats');
      renderStats();
    } catch (err) {
      toast(t('statsRefreshFailed', { error: err.message }), 'error');
    }
  }

  function renderStats() {
    const box = $('#stats');
    const s = state.stats;
    if (!box || !s) return;
    const cards = [
      { label: t('statTotal'), value: s.total, cls: '', filter: {} },
      { label: t('statVerified'), value: s.verified, cls: 'accent-info', filter: { status: 'verified' } },
      { label: t('statCorroborated'), value: s.corroborated, cls: 'accent-good', filter: { status: 'corroborated' } },
      { label: t('statUnverified'), value: s.unverified, cls: 'accent-warn', filter: { status: 'unverified' } },
      { label: t('statDisputed'), value: s.disputed, cls: 'accent-bad', filter: { status: 'disputed' } },
      { label: t('statLocked'), value: s.locked, cls: 'accent-primary', filter: { locked: 'true' } },
      { label: t('statMissingPreview'), value: s.missing_preview, cls: 'accent-bad', filter: { preview: 'none' } },
      { label: t('statLocalPreview'), value: s.local_preview, cls: 'accent-info', filter: { preview: 'local' } },
    ];
    state.statFilters = cards.map((card) => card.filter);
    box.innerHTML = cards
      .map(
        (card, index) => `
        <button type="button" class="stat ${card.cls}" data-stat-index="${index}">
          <span class="stat-value">${Number(card.value || 0)}</span>
          <span class="stat-label">${esc(card.label)}</span>
        </button>`
      )
      .join('');
  }


  // ---------------------------------------------------------------------
  // Jobs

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
    const running =
      state.jobs.find((job) => job.status === 'running') ||
      state.jobs.find((job) => job.status === 'pausing' || job.status === 'paused') ||
      state.jobs.find((job) => job.status === 'queued') ||
      (state.activeJobId ? state.jobs.find((job) => job.id === state.activeJobId) : null);
    renderActiveJob(running || null);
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
    const active = state.jobs.filter((job) =>
      ['queued', 'running', 'pausing', 'paused', 'cancelling'].includes(job.status)
    ).length;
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
        return `
          <button type="button" class="job-row${selected}" data-job-id="${esc(job.id)}">
            <span class="job-row-top">
              <span>${esc(jobTitle(job.kind))}${esc(jobSummary(job))}</span>
              <span class="badge ${jobStatusClass(job.status)}">${esc(jobStatusLabel(job.status))}</span>
            </span>
            <span class="job-row-sub">${esc(formatDate(job.created_at))} · ${esc(job.message || '')}</span>
          </button>`;
      })
      .join('');
  }

  function renderActiveJob(job) {
    // The running job is shown in the compact jobs card and its full log
    // lives on the scrape page.
    const box = $('#jobs-log');
    if (!box) return;
    if (!job) {
      box.innerHTML = '';
      return;
    }
    const progress =
      job.total > 0 ? ` (${Math.min(100, Math.round((job.done / job.total) * 100))}%)` : '';
    box.innerHTML = `<div class="chart-summary-row lead">${esc(
      `${jobTitle(job.kind)}${jobSummary(job)} — ${jobStatusLabel(job.status)}${progress}`
    )}</div><div class="chart-summary-row">${esc(job.message || '')}</div>`;
  }

  function setActiveJob(jobId) {
    // Job logs are on the scrape page.
    window.location.href = `/scrape#${encodeURIComponent(jobId)}`;
  }

  async function waitJob(jobId, onTick) {
    // Polls one job until it leaves the queue (dialog buttons wait for their
    // own priority job instead of firing and forgetting).
    for (;;) {
      const job = await api(`/api/jobs/${jobId}`);
      if (onTick) onTick(job);
      if (['done', 'error', 'cancelled'].includes(job.status)) return job;
      await new Promise((resolve) => window.setTimeout(resolve, 700));
    }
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
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // ---------------------------------------------------------------------
  // Catalog table

  function syncSelectPage() {
    const selectPage = $('#select-page');
    if (!selectPage) return;
    const pageIds = state.songs.map((song) => song.id);
    const checkedOnPage = pageIds.filter((id) => state.selected.has(id)).length;
    selectPage.checked = pageIds.length > 0 && checkedOnPage === pageIds.length;
    selectPage.indeterminate = checkedOnPage > 0 && checkedOnPage < pageIds.length;
  }

  function renderBulkBar() {
    const bar = $('#bulk-bar');
    if (!bar) return;
    if (!state.selected.size) {
      bar.hidden = true;
      syncSelectPage();
      return;
    }
    bar.hidden = false;
    $('#bulk-count').textContent = t('selectedCount', { n: state.selected.size });
    syncSelectPage();
  }

  function updateCatalogCount() {
    const el = $('#catalog-count');
    if (!el) return;
    if (!state.total) {
      el.textContent = t('catalogCount', { from: 0, to: 0, total: 0 });
      return;
    }
    const from = (state.page - 1) * state.perPage + 1;
    const to = Math.min(state.total, state.page * state.perPage);
    el.textContent = t('catalogCount', { from, to, total: state.total });
  }

  function updatePagination() {
    const info = $('#page-info');
    if (info) {
      info.textContent = t('pageInfo', { page: state.page, pages: state.pages, total: state.total });
    }
    $('#page-prev').disabled = state.page <= 1;
    $('#page-next').disabled = state.page >= state.pages;
  }

  let songsSeq = 0;

  async function loadSongs() {
    const seq = ++songsSeq;
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(state.filters)) {
      if (!value) continue;
      if (key === 'chart_year') params.set('chart_year', value);
      else if (key === 'chart_top') params.set('chart_top', value);
      else params.set(key, value);
    }
    params.set('page', String(state.page));
    params.set('per_page', String(state.perPage));

    const loading = $('#songs-loading');
    if (loading) loading.hidden = false;
    try {
      const data = await api(`/api/songs?${params.toString()}`);
      if (seq !== songsSeq) return;
      state.songs = data.items || [];
      state.total = data.total || 0;
      state.page = data.page || 1;
      state.pages = data.pages || 1;
      renderSongs();
      updatePagination();
      updateCatalogCount();
      renderBulkBar();
    } catch (err) {
      if (seq === songsSeq) toast(t('statsRefreshFailed', { error: err.message }), 'error');
    } finally {
      if (seq === songsSeq && loading) loading.hidden = true;
    }
  }

  function renderSongs() {
    const body = $('#songs-body');
    const tableWrap = $('.table-wrap');
    const empty = $('#songs-empty');
    if (!body) return;
    if (!state.songs.length) {
      body.innerHTML = '';
      if (tableWrap) tableWrap.hidden = true;
      if (empty) empty.hidden = false;
      return;
    }
    if (tableWrap) tableWrap.hidden = false;
    if (empty) empty.hidden = true;

    body.innerHTML = state.songs
      .map((song) => {
        const selected = state.selected.has(song.id);
        const pi = previewInfo(song);
        const genres = (song.genres || [])
          .map((slug) => `<span class="genre-chip">${esc(genreLabel(slug))}</span>`)
          .join('');
        const yearLabelText = song.year ?? '—';
        const precision =
          song.year_precision === 'day' || song.year_precision === 'month'
            ? `<span class="year-precision">${esc(song.year_precision)}</span>`
            : '';
        const yearTitle = song.year_date ? ` title="${esc(song.year_date)}"` : '';
        const playable = canPlay(song);
        const playDisabled = playable ? '' : 'disabled';
        return `
          <tr data-id="${song.id}" class="${selected ? 'selected' : ''}">
            <td data-col="check" data-label="">
              <input type="checkbox" class="row-check" data-id="${song.id}" ${
                selected ? 'checked' : ''
              } aria-label="${esc(t('selectRow', { title: song.title, artist: song.artist }))}">
            </td>
            <td data-col="song" data-label="${esc(t('thSong'))}">
              <div class="song-cell">
                <span class="song-title">${esc(song.title)}</span>
                <span class="song-artist">${esc(song.artist)}</span>
                ${song.status_note ? `<span class="song-note">${esc(song.status_note)}</span>` : ''}
              </div>
            </td>
            <td data-col="year" data-label="${esc(t('thYear'))}">
              <span class="year-cell"${yearTitle}>${esc(yearLabelText)}${precision}${
                song.year_locked
                  ? `<span class="lock-icon" title="${esc(t('lockedBadge'))}" aria-label="${esc(t('lockedBadge'))}">🔒</span>`
                  : ''
              }</span>
            </td>
            <td data-col="status" data-label="${esc(t('thStatus'))}">
              <span class="status-cell">${statusBadge(song.year_status)}${
                song.active ? '' : `<span class="badge muted">${esc(t('inactiveOnly'))}</span>`
              }</span>
            </td>
            <td data-col="chart" data-label="${esc(t('thChart'))}">
              <span class="chart-badges">${chartPlacementBadges(song)}</span>
            </td>
            <td data-col="genres" data-label="${esc(t('thGenres'))}">
              <span class="genres-cell">${genres || '<span class="hint">—</span>'}</span>
            </td>
            <td data-col="scope" data-label="${esc(t('thScope'))}">
              <span class="badge muted">${esc(scopeLabel(song.scope))}</span>
            </td>
            <td data-col="links" data-label="${esc(t('thLinks'))}">
              <span class="links-cell">${linkBadges(song)}</span>
            </td>
            <td data-col="preview" data-label="${esc(t('thPreview'))}">
              <span class="preview-cell" title="${esc(pi.title)}"><span class="preview-dot ${pi.cls}"></span>${esc(pi.label)}</span>
              ${clipBadge(song)}
            </td>
            <td data-col="actions" data-label="${esc(t('thActions'))}">
              <span class="actions-cell">
                <button type="button" class="btn sm icon primary play-btn" data-action="play" data-id="${song.id}"
                  aria-label="${esc(playable ? t('play') : t('noAudioTitle'))}" title="${esc(
                    playable ? t('play') : t('noAudioTitle')
                  )}" ${playDisabled}>▶</button>
                <button type="button" class="btn sm" data-action="edit" data-id="${song.id}">${esc(t('edit'))}</button>
              </span>
            </td>
          </tr>`;
      })
      .join('');
    syncPlayButtons();
  }

  function syncFilterControls() {
    const map = {
      'f-q': 'q',
      'f-status': 'status',
      'f-scope': 'scope',
      'f-genre': 'genre',
      'f-preview': 'preview',
      'f-locked': 'locked',
      'f-link': 'link',
      'f-chart-year': 'chart_year',
      'f-chart-top': 'chart_top',
      'f-sort': 'sort',
    };
    for (const [id, key] of Object.entries(map)) {
      const el = document.getElementById(id);
      if (el) el.value = state.filters[key] || '';
    }
    const perPage = $('#f-per-page');
    if (perPage) perPage.value = String(state.perPage);
    const selectPage = $('#select-page');
    if (selectPage) selectPage.checked = false;
    syncSelectPage();
  }

  async function refreshAll() {
    await Promise.allSettled([
      loadStats(),
      loadSongs(),
      loadGlobal(),
      loadLinkChecks(),
      loadClipsSummary(),
    ]);
  }

  function applyStatFilter(index) {
    const filter = state.statFilters[index] || {};
    state.filters = {
      q: '',
      status: '',
      scope: '',
      genre: '',
      preview: '',
      locked: '',
      link: '',
      chart_year: '',
      chart_top: '',
      sort: state.filters.sort || 'id_asc',
      ...filter,
    };
    state.page = 1;
    syncFilterControls();
    loadSongs();
    safeScrollTo('#catalog');
  }

  // ---------------------------------------------------------------------
  // Discovery


  // ---------------------------------------------------------------------
  // Enrichment / verification

  async function startEnrichFromPanel() {
    const statuses = [...state.enrichStatuses];
    if (!statuses.length) {
      toast(t('chooseStatus'), 'error');
      return;
    }
    const scope = $('#enrich-scope').value || null;
    const limit = clampInt($('#enrich-limit').value, 1, 500, 25);
    const wikidata = $('#enrich-wikidata').checked;
    const discogs = $('#enrich-discogs')?.checked ?? true;
    const job = await enqueue(() =>
      postJson('/api/enrich', { statuses, scope, limit, wikidata, discogs })
    );
    if (job) {
      toast(t('enrichQueued'), 'ok');
      safeScrollTo('#job-panel');
    }
  }

  async function recomputeStatuses() {
    const scope = $('#verify-scope')?.value || 'all';
    const body = {};
    if (scope === 'locked') body.locked_only = true;
    else if (scope !== 'all') body.statuses = scope.split(',').filter(Boolean);
    const box = $('#verify-result');
    try {
      const result = await postJson('/api/verify', body);
      const summary = t('verifyDone', { checked: result.checked, changed: result.changed });
      toast(summary, 'ok');
      if (box) box.innerHTML = `<div class="chart-summary-row lead">${esc(summary)}</div>`;
      refreshAll();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // ---------------------------------------------------------------------
  // Bulk actions

  async function bulkApply(patch, { clear = true } = {}) {
    const ids = [...state.selected];
    if (!ids.length) {
      toast(t('selectFirst'), 'error');
      return;
    }
    try {
      const result = await postJson('/api/songs/bulk', { song_ids: ids, patch });
      toast(t('bulkUpdated', { n: result.count }), 'ok');
      if (clear) {
        state.selected.clear();
        renderBulkBar();
      }
      await refreshAll();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function bulkEnrich() {
    const ids = [...state.selected];
    if (!ids.length) {
      toast(t('selectFirst'), 'error');
      return;
    }
    const job = await enqueue(() => postJson('/api/enrich', { song_ids: ids }));
    if (job) toast(t('enrichQueued'), 'ok');
  }

  async function bulkIdentify() {
    const ids = [...state.selected];
    if (!ids.length) {
      toast(t('selectFirst'), 'error');
      return;
    }
    const job = await enqueue(() =>
      postJson('/api/links/discogs/repair', { song_ids: ids, identify: true })
    );
    if (job) {
      toast(t('identifyBatchStarted', { n: ids.length }), 'ok');
      safeScrollTo('#jobs-list');
    }
  }

  async function bulkCheckAudio() {
    const ids = [...state.selected];
    if (!ids.length) {
      toast(t('selectFirst'), 'error');
      return;
    }
    const job = await enqueue(() => postJson('/api/check-audio', { song_ids: ids }));
    if (job) toast(t('checkQueued'), 'ok');
  }

  // ---------------------------------------------------------------------
  // Player

  function handlePlayRejection(err) {
    if (!err) return;
    if (err.name === 'AbortError' || err.name === 'NotSupportedError') return;
    toast(t('playError'), 'error');
  }

  // One place that starts playback: a finished clip restarts, a loaded one
  // resumes. Re-assigning the same src is avoided: browsers may drop the
  // ready state and silently refuse to play.
  function requestPlay() {
    const audio = state.audio;
    if (!audio || !state.playerSong) return;
    try {
      if (audio.ended) audio.currentTime = 0;
    } catch {
      /* ignore */
    }
    if (audio.readyState === 0) audio.load();
    const promise = audio.play();
    if (promise && promise.catch) promise.catch(handlePlayRejection);
  }

  function updatePlayerToggle() {
    const btn = $('#player-toggle');
    if (!btn || !state.audio) return;
    const paused = state.audio.paused;
    btn.textContent = paused ? '▶' : '⏸';
    btn.setAttribute('aria-label', paused ? t('play') : t('pause'));
  }

  function updateSeek() {
    const audio = state.audio;
    if (!audio) return;
    const duration = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 30;
    const current = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
    const seek = $('#player-seek');
    if (seek && document.activeElement !== seek) {
      seek.value = String(Math.min(100, (current / duration) * 100));
    }
    const time = $('#player-time');
    if (time) time.textContent = `${fmtTime(current)} / ${fmtTime(duration)}`;
  }

  function closePlayer() {
    const audio = state.audio;
    if (audio) {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    }
    state.playerSong = null;
    state.previewAutoRetryFor = null;
    state.previewRefreshInFlight = null;
    const player = $('#player');
    if (player) player.hidden = true;
    document.body.classList.remove('has-player');
    updatePlayerToggle();
    syncPlayButtons();
  }

  function playSong(song) {
    if (!song) return;
    const source = audioSource(song);
    if (!source) {
      toast(t('noPreviewPlay'), 'error');
      return;
    }
    const audio = state.audio;
    state.previewAutoRetryFor = null;
    state.previewRefreshInFlight = null;
    if (state.playerSong && state.playerSong.id === song.id) {
      if (audio.paused) requestPlay();
      else audio.pause();
      return;
    }
    state.playerSong = {
      id: song.id,
      title: song.title,
      artist: song.artist,
      preview_url: source,
      is_clip: Boolean(!song.preview_url && source),
      deezer_url:
        song.deezer_url ||
        (song.deezer_id ? `https://www.deezer.com/track/${song.deezer_id}` : null),
    };
    const player = $('#player');
    if (player) player.hidden = false;
    document.body.classList.add('has-player');
    $('#player-title').textContent = song.title;
    $('#player-artist').textContent = song.artist;
    const link = $('#player-deezer');
    if (state.playerSong.deezer_url) {
      link.href = state.playerSong.deezer_url;
      link.hidden = false;
    } else {
      link.hidden = true;
    }
    const refreshPlayer = $('#player-refresh');
    if (refreshPlayer) refreshPlayer.hidden = state.playerSong.is_clip;
    audio.src = source;
    try {
      audio.currentTime = 0;
    } catch {
      /* ignore */
    }
    const seek = $('#player-seek');
    if (seek) seek.value = '0';
    const time = $('#player-time');
    if (time) time.textContent = '0:00 / 0:30';
    requestPlay();
    updatePlayerToggle();
    syncPlayButtons();
  }

  function applyPreviewUpdate(songId, previewUrl) {
    const row = state.songs.find((song) => song.id === songId);
    if (row) {
      row.preview_url = previewUrl;
      row.has_preview = Boolean(previewUrl);
      row.preview_ok = null;
    }
    if (state.playerSong && state.playerSong.id === songId) {
      state.playerSong.preview_url = previewUrl;
    }
    if (state.detail && state.detail.id === songId) {
      state.detail.preview_url = previewUrl;
    }
  }

  async function refreshPreviewForSong(songId, { silent = false } = {}) {
    const current = state.songs.find((song) => song.id === songId);
    if (current && current.stream_url && !current.preview_url) {
      if (!silent) toast(t('clipPlaying'), 'ok');
      return { preview_url: current.stream_url };
    }
    try {
      const result = await postJson(`/api/songs/${songId}/refresh-preview`, {});
      applyPreviewUpdate(songId, result.preview_url);
      if (!silent) toast(t('previewRefreshed'), 'ok');
      refreshAll();
      if (state.editingId === songId && state.modalOpen) {
        try {
          state.detail = await api(`/api/songs/${songId}`);
          renderModal();
        } catch (err) {
          console.warn(err);
        }
      }
      return result;
    } catch (err) {
      toast(t('previewFailed', { error: err.message }), 'error');
      return null;
    }
  }

  async function refreshPlayerPreview() {
    const ps = state.playerSong;
    if (!ps) return;
    state.previewAutoRetryFor = null;
    const result = await refreshPreviewForSong(ps.id);
    if (!result || state.playerSong !== ps) return;
    if (result.preview_url) {
      state.audio.src = result.preview_url;
      try {
        state.audio.currentTime = 0;
      } catch {
        /* ignore */
      }
      state.audio.play().catch(handlePlayRejection);
    } else {
      toast(t('noPreviewPlay'), 'error');
    }
  }

  async function handleAudioError() {
    const ps = state.playerSong;
    const audio = state.audio;
    updatePlayerToggle();
    syncPlayButtons();
    if (!ps || !audio || !audio.getAttribute('src')) return;
    if (ps.is_clip) {
      // The server-side clip is already stored: retry it once through the
      // canonical clip URL (the stored link may be from an older response),
      // then refresh the song data so the dialog shows the real clip state.
      if (ps.clipRetried) {
        toast(t('clipPlayError'), 'error');
      } else {
        ps.clipRetried = true;
        ps.preview_url = `/api/clips/${ps.id}`;
        audio.src = ps.preview_url;
        audio.load();
        requestPlay();
      }
      if (state.editingId === ps.id && state.modalOpen) {
        api(`/api/songs/${ps.id}`)
          .then((detail) => {
            state.detail = detail;
            if (state.modalOpen) renderModal();
          })
          .catch(() => {});
      }
      return;
    }
    if (state.previewRefreshInFlight === ps.id) return;
    if (state.previewAutoRetryFor === ps.id) {
      toast(t('playError'), 'error');
      return;
    }
    // Deezer preview URLs expire. On the first playback error refresh the
    // track URL from the server and retry automatically; only report the
    // failure if the refreshed URL still cannot be played.
    state.previewAutoRetryFor = ps.id;
    state.previewRefreshInFlight = ps.id;
    const result = await refreshPreviewForSong(ps.id, { silent: true });
    if (state.previewRefreshInFlight === ps.id) state.previewRefreshInFlight = null;
    if (state.playerSong !== ps) return;
    if (!result) return;
    if (!result.preview_url) {
      toast(t('noPreviewPlay'), 'error');
      return;
    }
    audio.src = result.preview_url;
    try {
      audio.currentTime = 0;
    } catch {
      /* ignore */
    }
    requestPlay();
  }

  function syncPlayButtons() {
    const current = state.playerSong;
    const audio = state.audio;
    const playing = Boolean(current && audio && !audio.paused);
    $$('.play-btn').forEach((btn) => {
      const id = Number(btn.dataset.id);
      const isCurrent = Boolean(current && current.id === id);
      const isPlaying = isCurrent && playing;
      btn.textContent = isPlaying ? '⏸' : '▶';
      btn.setAttribute('aria-label', isPlaying ? t('pause') : t('play'));
      btn.title = isPlaying ? t('pause') : t('play');
      const row = btn.closest('tr');
      if (row) row.classList.toggle('playing', isCurrent);
    });
    const modalBtn = $('#modal-play');
    if (modalBtn && state.detail) {
      const isCurrent = Boolean(current && current.id === state.detail.id && playing);
      modalBtn.textContent = isCurrent ? `⏸ ${t('pause')}` : `▶ ${t('playAudioBtn')}`;
      modalBtn.disabled = !canPlay(state.detail);
    }
  }

  // ---------------------------------------------------------------------
  // Modal / detail drawer

  function auditChanges(before, after) {
    if (!before || !after) return '';
    const keys = new Set([...Object.keys(before), ...Object.keys(after)]);
    const parts = [];
    const formatValue = (value) => {
      if (value === null || value === undefined || value === '') return t('emptyValue');
      if (Array.isArray(value)) return value.length ? value.join(', ') : t('emptyValue');
      if (typeof value === 'boolean') return value ? t('yes') : t('no');
      return String(value);
    };
    for (const key of keys) {
      const a = before[key];
      const b = after[key];
      if (JSON.stringify(a) === JSON.stringify(b)) continue;
      parts.push(t('auditChange', { key, before: formatValue(a), after: formatValue(b) }));
    }
    return parts.join(' · ');
  }

  function evidenceSourceClass(source) {
    if (source.startsWith('second:')) return 'primary';
    return (
      {
        musicbrainz: 'info',
        wikidata: 'ok',
        discogs: 'warn',
        manual: 'primary',
        deezer_hint: 'muted',
      }[source] || 'muted'
    );
  }

  async function openModal(songId) {
    state.lastFocused = document.activeElement;
    state.editingId = songId;
    state.detail = null;
    state.modalOpen = true;
    state.modalStatus = null;
    const modal = $('#modal');
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
    $('#modal-title').textContent = t('loadingSong');
    $('#modal-sub').textContent = '';
    $('#modal-body').innerHTML = `<div class="loading"><span class="spinner"></span><span>${esc(
      t('loadingSong')
    )}</span></div>`;
    const panel = $('.modal', modal);
    if (panel) panel.focus();
    try {
      const detail = await api(`/api/songs/${songId}`);
      if (state.editingId !== songId || !state.modalOpen) return;
      state.detail = detail;
      renderModal();
    } catch (err) {
      if (state.editingId !== songId || !state.modalOpen) return;
      $('#modal-body').innerHTML = `<p class="empty">${esc(err.message)}</p>`;
      toast(err.message, 'error');
    }
  }

  function closeModal() {
    if (!state.modalOpen) return;
    state.modalOpen = false;
    state.editingId = null;
    state.detail = null;
    state.modalStatus = null;
    const modal = $('#modal');
    modal.hidden = true;
    document.body.style.overflow = '';
    $('#modal-body').innerHTML = '';
    if (state.lastFocused && typeof state.lastFocused.focus === 'function') {
      try {
        state.lastFocused.focus();
      } catch {
        /* ignore */
      }
    }
    state.lastFocused = null;
  }

  function modalEvidence(d, sources) {
    return (d.evidence || []).filter((item) => sources.includes(item.source));
  }

  function identityRow(item) {
    const link = item.source_url
      ? `<a class="mono" href="${esc(item.source_url)}" target="_blank" rel="noopener">${esc(
          item.external_id || '↗'
        )}</a>`
      : `<span class="mono">${esc(item.external_id || '—')}</span>`;
    const details = [
      item.kind === 'identification' ? t('identityKindIdentification') : t('identityKindYear'),
      item.proposed_date || '',
      item.match_score !== null && item.match_score !== undefined
        ? `${t('matchLabel')} ${Number(item.match_score).toFixed(3)}`
        : '',
      item.detail || '',
    ]
      .filter(Boolean)
      .join(' · ');
    return `<div class="identity-row">
      ${link}
      ${item.proposed_year ? `<span class="badge ok">${esc(item.proposed_year)}</span>` : ''}
      <span class="hint">${esc(shortMessage(details, 240))}</span>
    </div>`;
  }

  function renderModal() {
    const d = state.detail;
    if (!d) return;
    const modal = $('#modal');
    $('#modal-title').textContent = `${d.artist} — ${d.title}`;
    $('#modal-sub').innerHTML = `#${d.id} · ${esc(scopeLabel(d.scope))} · ${esc(
      statusLabel(d.year_status)
    )}${d.year_locked ? ` · 🔒 ${esc(t('lockedBadge'))}` : ''} · ${
      d.playable ? esc(t('playable')) : esc(t('nonPlayable'))
    }${d.active ? '' : ` · ${esc(t('inactiveOnly'))}`}`;
    const deezerTracks = (d.tracks || []).filter((track) => track.provider === 'deezer');
    const deezerTrack =
      deezerTracks.find((track) => track.is_preferred) || deezerTracks[0] || null;
    const hasDeezer = Boolean(d.deezer_id || deezerTrack);
    const deezerPreviewUrl = deezerTrack
      ? deezerTrack.preview_url
      : d.deezer_id
      ? d.preview_url
      : null;
    const deezerPreviewOk = deezerTrack ? deezerTrack.preview_ok : d.preview_ok;
    const previewDate =
      (deezerTrack && (deezerTrack.preview_checked_at || deezerTrack.release_date)) || '—';
    const dPi = hasDeezer
      ? previewInfo({
          has_preview: Boolean(deezerPreviewUrl),
          preview_url: deezerPreviewUrl,
          preview_ok: deezerPreviewOk,
        })
      : { cls: '', label: t('noDeezerTrack'), title: t('noDeezerTrack') };

    const genreChips = (state.meta?.genres || [])
      .map(
        (genre) =>
          `<label class="chip"><input type="checkbox" value="${esc(genre.slug)}" ${
            (d.genres || []).includes(genre.slug) ? 'checked' : ''
          }>${esc(genreLabel(genre.slug))}</label>`
      )
      .join('');

    const tracksHtml = (d.tracks || []).length
      ? d.tracks
          .map(
            (track) => `
            <div class="track-row">
              <div class="track-top">
                <strong>${esc(track.title)}</strong>
                ${track.is_preferred ? `<span class="badge primary">${esc(t('preferredYes'))}</span>` : ''}
                <span class="badge muted">${esc(track.provider)}</span>
                ${
                  track.deezer_id
                    ? `<a href="https://www.deezer.com/track/${esc(track.deezer_id)}" target="_blank" rel="noopener">${esc(t('deezerLink'))}</a>`
                    : ''
                }
                ${
                  track.preview_url
                    ? `<span class="badge ${track.preview_ok === false ? 'danger' : 'ok'}">${esc(
                        previewInfo({
                          has_preview: true,
                          preview_url: track.preview_url,
                          preview_ok: track.preview_ok,
                        }).label
                      )}</span>`
                    : `<span class="badge muted">${esc(t('previewMissing'))}</span>`
                }
              </div>
              <div class="track-meta">${esc(track.artist)}${track.album ? ` · ${esc(track.album)}` : ''}</div>
              <div class="track-meta">${esc(t('releaseDateLabel'))}: ${esc(
                track.release_date || '—'
              )} · ${esc(t('durationLabel'))}: ${esc(fmtDuration(track.duration_ms))}${
                track.isrc ? ` · ${esc(t('isrcLabel'))}: <span class="mono">${esc(track.isrc)}</span>` : ''
              }${track.bpm ? ` · BPM ${esc(track.bpm)}` : ''}</div>
              ${track.discovered_via ? `<div class="track-meta">${esc(track.discovered_via)}</div>` : ''}
            </div>`
          )
          .join('')
      : `<p class="hint">${esc(t('tracksEmpty'))}</p>`;

    const mbEvidence = modalEvidence(d, ['musicbrainz']);
    const mbLinked = Boolean(d.mb_recording_id) || mbEvidence.length > 0;
    const discogsEvidence = modalEvidence(d, ['discogs']);
    const discogsLinked =
      Boolean(d.discogs_release_id) ||
      discogsEvidence.some((item) => {
        const id = String(item.external_id || '');
        return id.startsWith('release:') || id.startsWith('release@') || /^\d+$/.test(id);
      });
    const trackIsrc = deezerTrack && deezerTrack.isrc ? deezerTrack.isrc : null;
    const mbWiki = (d.evidence || []).find((item) => item.source === 'wikidata');
    const mbSection = `<section class="modal-section" id="musicbrainz-section">
      <h3>${esc(t('secMusicBrainz'))} <span class="badge ${mbLinked ? 'ok' : 'muted'}">${esc(
      mbLinked ? t('linked') : t('linkMissingGeneric')
    )}</span></h3>
      <p class="hint">${esc(t('secMusicBrainzHint'))}</p>
      <div class="identity-list">
        ${
          d.mb_recording_id
            ? `<div class="identity-row"><span class="mono">${esc(d.mb_recording_id)}</span><a href="https://musicbrainz.org/recording/${esc(
                d.mb_recording_id
              )}" target="_blank" rel="noopener">${esc(t('mbLink'))}</a>${
                d.mb_release_group_id
                  ? ` · <span class="mono">${esc(d.mb_release_group_id)}</span>`
                  : ''
              }</div>`
            : ''
        }
        ${mbEvidence.map(identityRow).join('')}
        ${
          mbWiki
            ? `<div class="identity-row"><a href="https://www.wikidata.org/wiki/${esc(
                (mbWiki.external_id || '').split('@')[0]
              )}" target="_blank" rel="noopener">${esc(t('wdLink'))}</a><span class="hint">${esc(
                `${mbWiki.proposed_year || ''} · ${mbWiki.detail || ''}`
              )}</span></div>`
            : ''
        }
        ${trackIsrc ? `<div class="identity-row"><span class="hint">${esc(t('isrcLabel'))}: <span class="mono">${esc(trackIsrc)}</span></span></div>` : ''}
        ${!mbLinked && !trackIsrc ? `<p class="hint">${esc(t('identityEmpty'))}</p>` : ''}
      </div>
      <div class="modal-actions">
        <button type="button" class="btn" id="mb-repair-btn" data-tip-i18n="mbRepairTip">${esc(t('linkRepairNow'))}</button>
        <button type="button" class="btn ghost" id="mb-enrich-btn" data-tip-i18n="mbEnrichTip">${esc(t('mbEnrichBtn'))}</button>
      </div>
    </section>`;
    const discogsSection = `<section class="modal-section" id="discogs-section">
      <h3>${esc(t('secDiscogs'))} <span class="badge ${discogsLinked ? 'ok' : 'muted'}">${esc(
      discogsLinked ? t('linked') : t('linkMissingGeneric')
    )}</span></h3>
      <p class="hint">${esc(t('secDiscogsHint'))}</p>
      <div class="identity-list">
        ${
          d.discogs_url
            ? `<div class="identity-row"><a href="${esc(d.discogs_url)}" target="_blank" rel="noopener">${esc(
                t('openDiscogs')
              )}</a></div>`
            : ''
        }
        ${discogsEvidence.map(identityRow).join('')}
        ${!discogsLinked ? `<p class="hint">${esc(t('identityEmpty'))}</p>` : ''}
      </div>
      <div class="modal-actions">
        <button type="button" class="btn" id="discogs-repair-btn" data-tip-i18n="discogsRepairTip">${esc(t('linkRepairNow'))}</button>
        <button type="button" class="btn ghost" id="discogs-enrich-btn" data-tip-i18n="discogsEnrichTip">${esc(t('discogsEnrichBtn'))}</button>
      </div>
    </section>`;

    const chartsHtml = (d.charts || []).length
      ? d.charts
          .map((chart) => {
            const meta = [
              chart.chart_name,
              chart.category,
              chart.rank ? `#${chart.rank}` : '',
              chart.placement_label || '',
              chart.weeks_on_chart ? t('chartWeeksShort', { n: chart.weeks_on_chart }) : '',
              chart.peak_rank ? t('chartPeakShort', { n: chart.peak_rank }) : '',
            ]
              .filter(Boolean)
              .join(' · ');
            return `
            <div class="chart-row">
              <div class="chart-top">
                <strong>${chart.chart_year}</strong>
                ${
                  chart.source_url
                    ? `<a href="${esc(chart.source_url)}" target="_blank" rel="noopener">↗</a>`
                    : ''
                }
              </div>
              <div class="chart-meta">${esc(meta)}</div>
            </div>`;
          })
          .join('')
      : `<p class="hint">${esc(t('chartsEmpty'))}</p>`;

    const chartYears = [
      ...new Set(
        (d.charts || [])
          .map((chart) => Number(chart.chart_year))
          .filter((year) => Number.isFinite(year) && year > 0)
      ),
    ].sort((a, b) => a - b);
    const showChartYear = chartYears.length > 0 && (!d.year || !d.year_locked);
    const chartYearBox = showChartYear
      ? `<div class="chart-year-box" id="chart-year-box">
          <p class="hint">${esc(t('chartYearHint'))}</p>
          <div class="modal-actions chart-year-actions">
            ${chartYears
              .map(
                (year) =>
                  `<button type="button" class="btn primary chart-year-btn" data-chart-year="${year}">${esc(
                    t('chartYearUse', { year })
                  )}</button>`
              )
              .join('')}
            <label class="check">
              <input type="checkbox" id="chart-year-crosscheck" checked>
              <span>${esc(t('chartYearCrosscheck'))}</span>
            </label>
          </div>
        </div>`
      : '';

    const modalStatus = state.modalStatus || { text: '', level: '' };
    const evidenceHtml = (d.evidence || []).length
      ? d.evidence
          .map((ev) => {
            const yearText =
              ev.proposed_year !== null && ev.proposed_year !== undefined
                ? String(ev.proposed_year)
                : t('noYear');
            const toggle =
              ev.kind === 'identification'
                ? `<button type="button" class="btn sm ${
                    ev.status === 'dismissed' ? '' : 'ghost'
                  } evidence-toggle" data-evidence-id="${ev.id}" data-evidence-status="${
                    ev.status === 'dismissed' ? 'active' : 'dismissed'
                  }">${esc(
                    ev.status === 'dismissed' ? t('evidenceActivate') : t('evidenceDismiss')
                  )} · ${esc(ev.source)} · ${esc(ev.external_id || '')}</button>`
                : '';
            return `
            <div class="evidence-row">
              <div class="evidence-top">
                <span class="badge ${evidenceSourceClass(ev.source)}">${esc(
                  ev.source.startsWith('second:')
                    ? `${t('secondSourceBadge')}: ${ev.source.slice(7)}`
                    : ev.source
                )}</span>
                <strong>${esc(yearText)}${
                  ev.proposed_date
                    ? ` <span class="hint">(${esc(ev.proposed_date)})</span>`
                    : ''
                }</strong>
                ${
                  ev.match_score !== null && ev.match_score !== undefined
                    ? `<span class="score-pill">${esc(t('matchLabel'))} ${Number(
                        ev.match_score
                      ).toFixed(3)}</span>`
                    : ''
                }
                ${
                  ev.source_url
                    ? `<a class="mono" href="${esc(ev.source_url)}" target="_blank" rel="noopener">${esc(
                        ev.external_id
                      )} ↗</a>`
                    : `<span class="mono">${esc(ev.external_id)}</span>`
                }
                <span class="hint">${esc(t('fetchedLabel'))} ${esc(
                  formatDate(ev.fetched_at)
                )}</span>
                ${toggle}
              </div>
              ${ev.detail ? `<div class="evidence-detail">${esc(ev.detail)}</div>` : ''}
            </div>`;
          })
          .join('')
      : `<p class="hint">${esc(t('evidenceEmpty'))}</p>`;

    const auditsHtml = (d.audits || []).length
      ? d.audits
          .map((audit) => {
            const changes = auditChanges(audit.before, audit.after);
            return `
            <div class="audit-row">
              <div class="audit-top">
                <span class="badge muted">${esc(audit.action)}</span>
                <span class="hint">${esc(audit.actor)} · ${esc(formatDate(audit.at))}</span>
              </div>
              ${audit.note ? `<div>${esc(audit.note)}</div>` : ''}
              ${changes ? `<div class="audit-meta">${esc(changes)}</div>` : ''}
            </div>`;
          })
          .join('')
      : `<p class="hint">${esc(t('auditsEmpty'))}</p>`;

    const scopeOpts = (state.meta?.scopes || [])
      .map(
        (scope) =>
          `<option value="${esc(scope.value)}" ${scope.value === d.scope ? 'selected' : ''}>${esc(
            scopeLabel(scope.value)
          )}</option>`
      )
      .join('');
    const statusOpts = (state.meta?.statuses || [])
      .map(
        (status) =>
          `<option value="${esc(status.value)}" ${
            status.value === d.year_status ? 'selected' : ''
          }>${esc(statusLabel(status.value))}</option>`
      )
      .join('');

    $('#modal-body').innerHTML = `
      <div class="detail-links">
        <button type="button" class="btn sm primary" id="modal-play">▶ ${esc(t('playAudioBtn'))}</button>
        ${
          d.mb_recording_id
            ? `<a class="btn sm" href="https://musicbrainz.org/recording/${esc(d.mb_recording_id)}" target="_blank" rel="noopener">${esc(t('mbLink'))}</a>`
            : ''
        }
        ${
          d.wikidata_qid
            ? `<a class="btn sm" href="https://www.wikidata.org/wiki/${esc(String(d.wikidata_qid).split(',')[0])}" target="_blank" rel="noopener">${esc(t('wdLink'))}</a>`
            : ''
        }
      </div>

      <form id="meta-form" class="modal-section" autocomplete="off">
        <h3>${esc(t('secOrganize'))}</h3>
        <div class="modal-grid">
          <label class="field full">
            <span>${esc(t('titleLabel'))}</span>
            <input type="text" id="meta-title" maxlength="500" required value="${esc(d.title)}">
          </label>
          <label class="field full">
            <span>${esc(t('artistLabel'))}</span>
            <input type="text" id="meta-artist" maxlength="300" required value="${esc(d.artist)}">
          </label>
          <label class="field">
            <span>${esc(t('scopeLabel'))}</span>
            <select id="meta-scope">${scopeOpts}</select>
          </label>
          <div class="field full">
            <span>${esc(t('genresLabel'))}</span>
            <div class="chips" id="meta-genres">${genreChips || `<span class="hint">—</span>`}</div>
          </div>
        </div>
        <label class="check">
          <input type="checkbox" id="meta-active" ${d.active ? 'checked' : ''}>
          <span>${esc(t('activeLabel'))}</span>
        </label>
        <div class="modal-actions">
          <button type="submit" class="btn primary">${esc(t('saveMeta'))}</button>
          ${d.year_locked ? `<span class="badge primary">🔒 ${esc(t('lockedBadge'))}</span>` : ''}
        </div>
      </form>

      <form id="override-form" class="modal-section" autocomplete="off">
        <h3>${esc(t('secOverride'))} ${
          d.year_locked ? `<span class="badge primary">🔒 ${esc(t('lockedBadge'))}</span>` : ''
        }</h3>
        <p class="hint">${esc(t('overrideHint'))}</p>
        ${chartYearBox}
        <div class="modal-grid">
          <label class="field">
            <span>${esc(t('yearLabel'))}</span>
            <input type="number" id="override-year" min="1000" max="2100" step="1" required value="${d.year ?? ''}">
          </label>
          <label class="field">
            <span>${esc(t('yearDateLabel'))}</span>
            <input type="text" id="override-date" maxlength="10" placeholder="YYYY-MM-DD" value="${esc(d.year_date || '')}">
          </label>
          <label class="field">
            <span>${esc(t('yearStatusLabel'))}</span>
            <select id="override-status">${statusOpts}</select>
          </label>
          <label class="field full">
            <span>${esc(t('overrideNoteLabel'))}</span>
            <textarea id="override-note" required placeholder="${esc(t('overrideNotePh'))}"></textarea>
          </label>
          <label class="field">
            <span>${esc(t('sourceLabel'))}</span>
            <input type="text" id="override-source-name" maxlength="64" list="second-source-options" placeholder="${esc(
              t('sourcePlaceholder')
            )}">
          </label>
          <datalist id="second-source-options">
            ${SECOND_SOURCES.map((name) => `<option value="${esc(name)}"></option>`).join('')}
          </datalist>
          <label class="field full">
            <span>${esc(t('sourceUrlLabel'))}</span>
            <input type="url" id="override-source" placeholder="https://…">
          </label>
          <label class="field full">
            <span>${esc(t('sourceDetailLabel'))}</span>
            <input type="text" id="override-source-detail" maxlength="1000" placeholder="${esc(
              t('sourceDetailPlaceholder')
            )}">
          </label>
        </div>
        <p class="hint">${esc(t('secondSourceHint'))}</p>
        <div class="modal-actions">
          <button type="submit" class="btn primary">${esc(t('saveOverride'))}</button>
          ${d.year_locked ? `<button type="button" class="btn" id="unlock-btn">${esc(t('unlockYear'))}</button>` : ''}
        </div>
      </form>

      <section class="modal-section" id="deezer-section">
        <h3>${esc(t('secTracks'))} <span class="badge muted">${(d.tracks || []).length}</span></h3>
        <p class="hint">${esc(t('secDeezerHint'))}</p>
        <p class="hint"><span class="preview-dot ${dPi.cls}"></span>${esc(t('preview'))}: ${esc(
          dPi.label
        )}${hasDeezer && d.album ? ` · ${esc(t('albumLabel'))}: ${esc(d.album)}` : ''}${
          hasDeezer ? ` · ${esc(t('previewHint', { date: previewDate }))}` : ''
        }</p>
        ${
          hasDeezer
            ? ''
            : `<p class="hint warn">${esc(t('noDeezerHint'))}</p>`
        }
        <div class="modal-actions">
          <button type="button" class="btn sm" id="modal-play-deezer" ${
            !hasDeezer || !deezerPreviewUrl ? 'disabled' : ''
          }>▶ ${esc(t('playDeezerPreview'))}</button>
          <button type="button" class="btn sm" id="modal-refresh-preview" ${
            !hasDeezer ? 'disabled' : ''
          }>↻ ${esc(t('refreshPreviewBtn'))}</button>
          <button type="button" class="btn sm" id="modal-check-preview" ${
            !hasDeezer ? 'disabled' : ''
          }>✓ ${esc(t('checkPreviewBtn'))}</button>
          ${
            hasDeezer && d.deezer_url
              ? `<a class="btn sm" href="${esc(d.deezer_url)}" target="_blank" rel="noopener">${esc(t('deezerLink'))}</a>`
              : ''
          }
          ${
            !hasDeezer
              ? `<button type="button" class="btn sm primary" id="deezer-search-btn" data-tip-i18n="deezerSearchBtnTip">⌕ ${esc(
                  t('deezerSearchBtn')
                )}</button>
                 <button type="button" class="btn sm" id="deezer-search-deezer-btn" data-tip-i18n="deezerSearchFullTip">⌕ ${esc(
                   t('deezerSearchFullBtn')
                 )}</button>`
              : ''
          }
        </div>
        <div id="deezer-search-result" class="chart-summary"></div>
        <div class="tracks-list">${tracksHtml}</div>
      </section>

      ${mbSection}

      ${discogsSection}

      <section class="modal-section" id="clip-section">
        <h3>${esc(t('clipSection'))} ${
          d.clip
            ? `<span class="badge ${
                d.clip.status === 'ready' && d.clip.url
                  ? 'ok'
                  : d.clip.status === 'ready'
                  ? 'warn'
                  : d.clip.status === 'error'
                  ? 'danger'
                  : 'info'
              }">${esc(
                d.clip.status === 'ready' && d.clip.url ? t('clipSource') : d.clip.status === 'ready' ? t('clipRedownloadBadge') : d.clip.status
              )}</span>`
            : ''
        }</h3>
        <p class="hint">${esc(t('clipHint'))}</p>
        ${
          d.clip && d.clip.video_id
            ? `<div class="identity-row"><span class="hint">${esc(t('clipStoredVideo'))}</span>
                <a class="mono" href="https://www.youtube.com/watch?v=${esc(d.clip.video_id)}" target="_blank" rel="noopener">youtube:${esc(
                  d.clip.video_id
                )}</a>
                ${
                  d.clip.start_s !== null && d.clip.start_s !== undefined
                    ? `<span class="hint">${esc(
                        t('clipStoredOffset', {
                          value: Math.round(d.clip.start_s),
                          length: Math.round(d.clip.length_s || 30),
                        })
                      )}</span>`
                    : ''
                }
                ${
                  d.clip.status === 'error' || (d.clip.status === 'ready' && !d.clip.url)
                    ? `<button type="button" class="btn sm" id="clip-redownload-btn" data-tip-i18n="clipRedownloadTip">${esc(
                        t('clipRedownloadBtn')
                      )}</button>`
                    : ''
                }</div>`
            : ''
        }
        ${
          d.clip && d.clip.discogs_url
            ? `<p class="hint"><a href="${esc(d.clip.discogs_url)}" target="_blank" rel="noopener">${esc(
                t('openDiscogs')
              )}</a>${
                d.clip.llm_model
                  ? ` · LLM: ${esc(d.clip.llm_model)}${d.clip.llm_confidence !== null && d.clip.llm_confidence !== undefined ? ` (${esc(t('llmConfidence', { value: d.clip.llm_confidence }))})` : ''}`
                  : ''
              }</p>`
            : ''
        }
        <div id="clip-status" class="hint clip-status${modalStatus.level ? ` ${esc(modalStatus.level)}` : ''}">${esc(
          modalStatus.text || ''
        )}</div>
        <div id="clip-candidates" class="clip-candidates"></div>
        ${
          d.clip && d.clip.status === 'candidate'
            ? `<p class="hint warn">${esc(t('clipCandidateHint'))}</p>`
            : d.clip && d.clip.status === 'error'
            ? `<p class="hint warn">${esc(t('clipFailed', { error: d.clip.error || '' }))}</p>`
            : ''
        }
        <div class="modal-actions">
          ${
            d.clip && d.clip.status === 'ready' && d.clip.url
              ? `<button type="button" class="btn" id="clip-play-btn" data-tip-i18n="clipPlayTip">▶ ${esc(t('clipAudition'))}</button>`
              : ''
          }
          ${d.clip && d.clip.video_url ? `<a class="btn ghost" href="${esc(d.clip.video_url)}" target="_blank" rel="noopener">YouTube ↗</a>` : ''}
          <button type="button" class="btn" id="identify-btn" data-tip-i18n="identifyTip">${esc(t('identify'))}</button>
          <button type="button" class="btn" id="identify-youtube-btn" data-tip-i18n="identifyVideoTip">${esc(t('identifyWithVideo'))}</button>
          <button type="button" class="btn" id="clip-search-btn" data-tip-i18n="clipSearchTip">${esc(t('clipSearch'))}</button>
          <button type="button" class="btn primary" id="clip-build-btn" data-tip-i18n="clipBuildTip">${esc(t('clipDownload'))}</button>
          ${d.clip ? `<button type="button" class="btn ghost" id="clip-delete-btn" data-tip-i18n="clipDeleteTip">${esc(t('clipDelete'))}</button>` : ''}
        </div>
        <p class="hint">${esc(t('clipLegal'))}</p>
      </section>

      <section class="modal-section" id="second-source-section">
        <h3>${esc(t('secondSourceTitle'))}</h3>
        <p class="hint">${esc(t('secondSourceHint2'))}</p>
        <div class="modal-grid">
          <label class="field">
            <span>${esc(t('sourceLabel'))}</span>
            <input type="text" id="ss-name" maxlength="64" list="second-source-options2" placeholder="${esc(
              t('sourcePlaceholder')
            )}">
          </label>
          <datalist id="second-source-options2">
            ${SECOND_SOURCES.map((name) => `<option value="${esc(name)}"></option>`).join('')}
          </datalist>
          <label class="field full">
            <span>${esc(t('sourceUrlLabel'))}</span>
            <input type="url" id="ss-url" placeholder="https://…">
          </label>
          <label class="field full">
            <span>${esc(t('sourceDetailLabel'))}</span>
            <input type="text" id="ss-detail" maxlength="2000" placeholder="${esc(
              t('sourceDetailPlaceholder')
            )}">
          </label>
        </div>
        <div class="modal-actions">
          <button type="button" class="btn" id="ss-save">${esc(t('secondSourceAdd'))}</button>
          <a class="btn ghost" href="/play" target="_blank" rel="noopener">${esc(t('openGame'))}</a>
        </div>
      </section>

      <section class="modal-section">
        <h3>${esc(t('chartsSection'))} <span class="badge muted">${(d.charts || []).length}</span></h3>
        <div class="charts-list">${chartsHtml}</div>
      </section>

      <section class="modal-section">
        <h3>${esc(t('secEvidence'))} <span class="badge muted">${(d.evidence || []).length}</span></h3>
        <div class="evidence-table" id="evidence-table">${evidenceHtml}</div>
        <p class="hint">${esc(t('evidenceHint'))}</p>
      </section>

      <section class="modal-section">
        <h3>${esc(t('secAudits'))} <span class="badge muted">${(d.audits || []).length}</span></h3>
        <div class="audit-list">${auditsHtml}</div>
      </section>
    `;
    bindModalEvents(modal);
    syncPlayButtons();
  }

  async function buildClip(videoUrl) {
    const d = state.detail;
    if (!d) return;
    const buttons = $$('#clip-section .btn');
    buttons.forEach((button) => {
      button.disabled = true;
    });
    setModalStatus(t('clipRunning'));
    try {
      await postJson(`/api/songs/${d.id}/clip`, videoUrl ? { video_url: videoUrl } : {});
      toast(t('clipDownloaded'), 'ok');
      state.detail = await api(`/api/songs/${d.id}`);
      if (state.modalOpen) renderModal();
      setModalStatus(t('clipDownloaded'), 'ok');
      await loadSongs();
    } catch (err) {
      const message = t('clipFailed', { error: err.message });
      toast(message, 'error');
      setModalStatus(message, 'error');
      buttons.forEach((button) => {
        button.disabled = false;
      });
    }
  }

  function bindModalEvents() {
    const detail = state.detail;
    if (!detail) return;

    const metaForm = $('#meta-form');
    if (metaForm) {
      metaForm.addEventListener('submit', async (event) => {
        event.preventDefault();
        const d = state.detail;
        if (!d) return;
        const title = $('#meta-title').value.trim();
        const artist = $('#meta-artist').value.trim();
        if (!title || !artist) {
          toast(t('titleLabel') + ' / ' + t('artistLabel') + '?', 'error');
          return;
        }
        const genres = $$('#meta-genres input:checked')
          .map((input) => input.value)
          .sort();
        const active = $('#meta-active').checked;
        const payload = {};
        if (title !== d.title) payload.title = title;
        if (artist !== d.artist) payload.artist = artist;
        const scope = $('#meta-scope').value;
        if (scope !== d.scope) payload.scope = scope;
        if (JSON.stringify(genres) !== JSON.stringify([...d.genres].sort())) payload.genres = genres;
        if (active !== d.active) payload.active = active;
        if (!Object.keys(payload).length) {
          toast(t('noChanges'));
          return;
        }
        try {
          const updated = await patchJson(`/api/songs/${d.id}`, payload);
          state.detail = updated;
          renderModal();
          await refreshAll();
          toast(t('metaSaved'), 'ok');
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    }

    const overrideForm = $('#override-form');
    if (overrideForm) {
      overrideForm.addEventListener('submit', async (event) => {
        event.preventDefault();
        const d = state.detail;
        if (!d) return;
        const yearRaw = $('#override-year').value.trim();
        const year = Number(yearRaw);
        if (!yearRaw || !Number.isInteger(year) || year < 1000 || year > 2100) {
          toast(t('yearRequired'), 'error');
          return;
        }
        const date = $('#override-date').value.trim();
        if (date && !/^\d{4}(-\d{2}(-\d{2})?)?$/.test(date)) {
          toast(t('dateInvalid'), 'error');
          return;
        }
        const note = $('#override-note').value.trim();
        if (!note) {
          toast(t('noteRequired'), 'error');
          return;
        }
        const sourceName = $('#override-source-name').value.trim();
        const sourceDetail = $('#override-source-detail').value.trim();
        const sourceUrl = $('#override-source').value.trim() || null;
        if (sourceName && !sourceUrl) {
          toast(t('sourceUrlRequired'), 'error');
          return;
        }
        const payload = {
          year,
          year_date: date || null,
          year_status: $('#override-status').value,
          year_locked: true,
          note,
          source_url: sourceUrl,
          second_source: sourceName || null,
          second_source_detail: sourceDetail || null,
        };
        try {
          const updated = await patchJson(`/api/songs/${d.id}`, payload);
          state.detail = updated;
          renderModal();
          await refreshAll();
          toast(t('overrideSaved'), 'ok');
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    }

    $$('.chart-year-btn').forEach((button) => {
      button.addEventListener('click', async () => {
        const d = state.detail;
        if (!d) return;
        const year = Number(button.dataset.chartYear);
        const crosscheck = $('#chart-year-crosscheck')?.checked ?? true;
        $$('.chart-year-btn').forEach((item) => {
          item.disabled = true;
        });
        setModalStatus(t('chartYearRunning', { year }));
        try {
          const result = await postJson(`/api/songs/${d.id}/chart-year`, {
            year,
            crosscheck,
          });
          state.detail = result.song || (await api(`/api/songs/${d.id}`));
          if (state.modalOpen) renderModal();
          const warnings = (result.warnings || []).filter(Boolean);
          const applied = result.applied !== false && result.year;
          const message = applied
            ? t('chartYearSaved', { year: result.year.year })
            : warnings[0] || t('chartYearFailed', { error: 'not applied' });
          setModalStatus([message, ...warnings].join('\n'), warnings.length ? 'error' : 'ok');
          toast(warnings.length ? warnings[0] : message, warnings.length ? 'error' : 'ok');
          await refreshAll();
        } catch (err) {
          const message = t('chartYearFailed', { error: err.message });
          setModalStatus(message, 'error');
          toast(message, 'error');
          $$('.chart-year-btn').forEach((item) => {
            item.disabled = false;
          });
        }
      });
    });

    const unlockBtn = $('#unlock-btn');
    if (unlockBtn) {
      unlockBtn.addEventListener('click', async () => {
        const d = state.detail;
        if (!d) return;
        try {
          const updated = await postJson(`/api/songs/${d.id}/unlock`, {});
          state.detail = updated;
          renderModal();
          await refreshAll();
          toast(t('yearUnlocked'), 'ok');
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    }

    const clipSearchBtn = $('#clip-search-btn');
    if (clipSearchBtn) {
      clipSearchBtn.addEventListener('click', async () => {
        const d = state.detail;
        if (!d) return;
        const box = $('#clip-candidates');
        clipSearchBtn.disabled = true;
        setModalStatus('…');
        try {
          const tools = await api('/api/clips/tools');
          const missing = Object.entries(tools)
            .filter(([name, ok]) => !ok && name !== 'yt_dlp')
            .map(([name]) => name);
          if (missing.length) throw new Error(t('clipToolsMissing', { tools: missing.join(', ') }));
          const result = await postJson(`/api/songs/${d.id}/clip/search`, {});
          setModalStatus(result.chosen ? result.chosen.title : '', 'ok');
          if (box) {
            box.innerHTML = `<p class="hint">${esc(t('clipCandidates'))}</p>` + (result.candidates || [])
              .map(
                (item) => `<div class="clip-candidate"><strong>${esc(item.title)}</strong>
                  <span class="hint">${esc(item.channel || '')} · ${item.duration ? Math.round(item.duration) + 's' : '?'} · ${esc(
                  item.score
                )}</span>
                  <button type="button" class="btn sm" data-clip-video="${esc(item.url)}">${esc(t('clipDownload'))}</button></div>`
              )
              .join('');
          }
        } catch (err) {
          setModalStatus(t('clipFailed', { error: err.message }), 'error');
        } finally {
          clipSearchBtn.disabled = false;
        }
      });
    }

    $('#ss-save')?.addEventListener('click', async () => {
      const d = state.detail;
      if (!d) return;
      const name = $('#ss-name').value.trim();
      const url = $('#ss-url').value.trim();
      if (!name) {
        toast(t('chooseStatus'), 'error');
        return;
      }
      try {
        state.detail = await postJson(`/api/songs/${d.id}/second-source`, {
          source: name,
          url: url || null,
          detail: $('#ss-detail').value.trim() || null,
        });
        if (state.modalOpen) renderModal();
        await loadSongs();
        toast(t('secondSourceSaved'), 'ok');
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    const closeAndReload = async () => {
      state.detail = await api(`/api/songs/${detail.id}`);
      if (state.modalOpen) renderModal();
      await Promise.allSettled([loadSongs(), loadStats(), loadLinkChecks()]);
    };
    const runSongRepair = async (provider, button) => {
      button.disabled = true;
      setModalStatus(t('linkRepairRunning'));
      try {
        // The identification path (Discogs + optional LLM, no YouTube search)
        // works on exactly this song and finds the release and the year. It
        // runs as a dedicated priority job, so this waits for its result.
        const job = await postJson(`/api/links/${provider}/repair`, {
          song_ids: [detail.id],
          identify: true,
        });
        const finished = await waitJob(job.id, (current) => {
          setModalStatus(
            `${t('linkRepairRunning')} ${current.message || ''}`.trim()
          );
        });
        const result = finished.result || {};
        const linked = (result.linked || []).find((item) => item.id === detail.id);
        const failed = (result.failed || []).find((item) => item.id === detail.id);
        let message;
        let level = 'ok';
        if (finished.status !== 'done') {
          message = t('linkRepairFailedOne', {
            error: finished.error || finished.message || finished.status,
          });
          level = 'error';
        } else if (linked) {
          message = t('linkRepairLinkedIdentified', {
            title: detail.title,
            year: linked.year || '—',
          });
        } else if (result.configured === false) {
          message = t('linkRepairNotConfigured', { provider });
          level = 'error';
        } else {
          message = t('linkRepairFailedOne', {
            error: (failed && failed.warning) || t('linkRepairNoMatch'),
          });
          level = 'error';
        }
        toast(message, level);
        setModalStatus('');
        await closeAndReload();
      } catch (err) {
        setModalStatus(t('linkRepairFailedOne', { error: err.message }), 'error');
        button.disabled = false;
      }
    };
    const identifyYoutubeBtn = $('#identify-youtube-btn');
    if (identifyYoutubeBtn) {
      identifyYoutubeBtn.addEventListener('click', async () => {
        identifyYoutubeBtn.disabled = true;
        setModalStatus(t('identifyRunning'));
        try {
          const result = await postJson(`/api/songs/${detail.id}/identify`, {
            use_llm: true,
            apply_year: true,
          });
          const year = ((result.year || {}).year) || null;
          const video = ((result.youtube || {}).chosen || {}).video_id || null;
          toast(
            t('identifyWithVideoDone', {
              year: year || '—',
              video: video ? `youtube:${video}` : '—',
            }),
            year || video ? 'ok' : 'error'
          );
          setModalStatus('');
          await closeAndReload();
        } catch (err) {
          setModalStatus(t('identifyFailed', { error: err.message }), 'error');
          identifyYoutubeBtn.disabled = false;
        }
      });
    }
    const mbRepairBtn = $('#mb-repair-btn');
    if (mbRepairBtn) {
      mbRepairBtn.addEventListener('click', () => runSongRepair('musicbrainz', mbRepairBtn));
    }
    const discogsRepairBtn = $('#discogs-repair-btn');
    if (discogsRepairBtn) {
      discogsRepairBtn.addEventListener('click', () => runSongRepair('discogs', discogsRepairBtn));
    }
    const mbEnrichBtn = $('#mb-enrich-btn');
    if (mbEnrichBtn) {
      mbEnrichBtn.addEventListener('click', async () => {
        mbEnrichBtn.disabled = true;
        setModalStatus(t('mbEnrichRunning'));
        try {
          await postJson('/api/enrich', {
            song_ids: [detail.id],
            wikidata: true,
            discogs: false,
            refresh: true,
          });
          toast(t('mbEnrichQueued'), 'ok');
        } catch (err) {
          setModalStatus(t('mbEnrichFailed', { error: err.message }), 'error');
          mbEnrichBtn.disabled = false;
        }
      });
    }
    const discogsEnrichBtn = $('#discogs-enrich-btn');
    if (discogsEnrichBtn) {
      discogsEnrichBtn.addEventListener('click', async () => {
        discogsEnrichBtn.disabled = true;
        setModalStatus(t('discogsEnrichRunning'));
        try {
          await postJson('/api/enrich', {
            song_ids: [detail.id],
            wikidata: false,
            discogs: true,
            refresh: true,
          });
          toast(t('discogsEnrichQueued'), 'ok');
        } catch (err) {
          setModalStatus(t('discogsEnrichFailed', { error: err.message }), 'error');
          discogsEnrichBtn.disabled = false;
        }
      });
    }

    const identifyBtn = $('#identify-btn');
    if (identifyBtn) {
      identifyBtn.addEventListener('click', async () => {
        const d = state.detail;
        if (!d) return;
        identifyBtn.disabled = true;
        setModalStatus(t('identifyRunning'));
        try {
          const result = await postJson(`/api/songs/${d.id}/identify`, { use_llm: true });
          state.detail = result.song || (await api(`/api/songs/${d.id}`));
          if (state.modalOpen) renderModal();
          const foundYear = result.year && result.year.year;
          const info = result.llm || {};
          const summary = t('identifyResult', {
            discogs: (result.discogs && result.discogs.release_id) || '—',
            video: (result.youtube && result.youtube.chosen && result.youtube.chosen.video_id) || '—',
            llm: info.choice ? `${info.choice} (${info.confidence ?? '?'})` : '—',
          });
          const warnings = (result.warnings || []).map(String).filter(Boolean);
          if (info.error && !warnings.some((item) => item.includes(info.error))) {
            warnings.push(`LLM: ${info.error}`);
          }
          const lines = [
            foundYear ? t('identifyYearApplied', { year: foundYear }) : t('identifyDone'),
            summary,
            ...warnings,
          ];
          const failed =
            Boolean(info.error) ||
            warnings.some((item) => /error|fail|not configured/i.test(item));
          setModalStatus(lines.join('\n'), failed ? 'error' : 'ok');
          toast(failed ? warnings[0] || info.error : summary, failed ? 'error' : 'ok');
          await loadSongs();
        } catch (err) {
          const message = t('identifyFailed', { error: err.message });
          setModalStatus(message, 'error');
          toast(message, 'error');
          const current = $('#identify-btn');
          if (current) current.disabled = false;
        }
      });
    }

    const clipBuildBtn = $('#clip-build-btn');
    if (clipBuildBtn) {
      clipBuildBtn.addEventListener('click', () => buildClip(null));
    }
    $('#clip-candidates')?.addEventListener('click', (event) => {
      const button = event.target.closest('[data-clip-video]');
      if (!button) return;
      buildClip(button.dataset.clipVideo);
    });

    const clipDeleteBtn = $('#clip-delete-btn');
    if (clipDeleteBtn) {
      clipDeleteBtn.addEventListener('click', async () => {
        const d = state.detail;
        if (!d) return;
        try {
          await fetch(`/api/songs/${d.id}/clip`, { method: 'DELETE' });
          toast(t('clipDeleted'), 'ok');
          state.detail = await api(`/api/songs/${d.id}`);
          if (state.modalOpen) renderModal();
          await loadSongs();
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    }

    const runDeezerSearch = async (button, identify) => {
      button.disabled = true;
      setModalStatus(t('deezerSearchRunning'));
      const box = $('#deezer-search-result');
      if (box) box.innerHTML = `<p class="hint">${esc(t('deezerSearchRunning'))}</p>`;
      try {
        const job = await postJson('/api/links/deezer/repair', {
          song_ids: [detail.id],
          identify,
        });
        const finished = await waitJob(job.id, (current) => {
          if (box) {
            box.innerHTML = `<p class="hint">${esc(
              `${t('deezerSearchRunning')} ${current.message || ''}`.trim()
            )}</p>`;
          }
        });
        const result = finished.result || {};
        const linked = (result.linked || []).find((item) => item.id === detail.id);
        const failed = (result.failed || []).find((item) => item.id === detail.id);
        const message = linked
          ? t('deezerSearchFound', {
              title: detail.title,
              deezer: linked.deezer_id || '—',
              match: linked.match || linked.method || '',
            })
          : t('deezerSearchNone', { error: (failed && failed.warning) || '' });
        if (box) box.innerHTML = `<div class="chart-summary-row lead">${esc(message)}</div>`;
        toast(message, linked ? 'ok' : 'error');
        setModalStatus('');
        await closeAndReload();
      } catch (err) {
        setModalStatus(t('deezerSearchFailed', { error: err.message }), 'error');
        button.disabled = false;
      }
    };
    const deezerSearchBtn = $('#deezer-search-btn');
    if (deezerSearchBtn) {
      deezerSearchBtn.addEventListener('click', () => runDeezerSearch(deezerSearchBtn, true));
    }
    const deezerSearchFullBtn = $('#deezer-search-deezer-btn');
    if (deezerSearchFullBtn) {
      deezerSearchFullBtn.addEventListener('click', () =>
        runDeezerSearch(deezerSearchFullBtn, false)
      );
    }

    $('#clip-redownload-btn')?.addEventListener('click', async () => {
      const d = state.detail;
      if (!d) return;
      try {
        const job = await postJson('/api/clips/redownload', {
          song_ids: [d.id],
          only_missing_clips: true,
        });
        toast(t('clipRedownloadQueued', { job: job.id }), 'ok');
        safeScrollTo('#jobs-list');
      } catch (err) {
        toast(t('clipRedownloadFailed', { error: err.message }), 'error');
      }
    });

    $('#evidence-table')?.addEventListener('click', async (event) => {
      const button = event.target.closest('[data-evidence-id]');
      if (!button) return;
      const d = state.detail;
      if (!d) return;
      try {
        await patchJson(`/api/evidence/${button.dataset.evidenceId}`, {
          status: button.dataset.evidenceStatus,
        });
        state.detail = await api(`/api/songs/${d.id}`);
        if (state.modalOpen) renderModal();
        await loadSongs();
      } catch (err) {
        toast(err.message, 'error');
      }
    });

    const playBtn = $('#modal-play');
    if (playBtn) {
      playBtn.addEventListener('click', () => {
        if (state.detail) playSong(state.detail);
      });
    }

    const clipPlayBtn = $('#clip-play-btn');
    if (clipPlayBtn) {
      clipPlayBtn.addEventListener('click', () => {
        if (state.detail) playSong(state.detail);
      });
    }

    const deezerPlayBtn = $('#modal-play-deezer');
    if (deezerPlayBtn) {
      deezerPlayBtn.addEventListener('click', async () => {
        const d = state.detail;
        if (!d) return;
        const tracks = d.tracks || [];
        const deezerTrack =
          tracks.find((track) => track.provider === 'deezer' && track.is_preferred) ||
          tracks.find((track) => track.provider === 'deezer') ||
          null;
        let previewUrl =
          (deezerTrack && deezerTrack.preview_url) ||
          (d.deezer_id ? d.preview_url : null);
        if (!previewUrl) {
          const result = await refreshPreviewForSong(d.id, { silent: true });
          if (!result || !result.preview_url) {
            toast(t('deezerPreviewUnavailable'), 'error');
            return;
          }
          previewUrl = result.preview_url;
        }
        playSong({ ...d, preview_url: previewUrl, stream_url: previewUrl, clip: null });
      });
    }

    const refreshBtn = $('#modal-refresh-preview');
    if (refreshBtn) {
      refreshBtn.addEventListener('click', async () => {
        const d = state.detail;
        if (!d) return;
        refreshBtn.disabled = true;
        try {
          const result = await postJson(`/api/songs/${d.id}/refresh-preview`, {});
          if (state.playerSong && state.playerSong.id === d.id) {
            state.playerSong.preview_url = result.preview_url;
          }
          state.detail = await api(`/api/songs/${d.id}`);
          if (state.modalOpen) renderModal();
          await refreshAll();
          toast(t('previewRefreshed'), 'ok');
        } catch (err) {
          toast(t('previewFailed', { error: err.message }), 'error');
          refreshBtn.disabled = false;
        }
      });
    }

    const checkBtn = $('#modal-check-preview');
    if (checkBtn) {
      checkBtn.addEventListener('click', async () => {
        const d = state.detail;
        if (!d) return;
        checkBtn.disabled = true;
        try {
          const result = await postJson(`/api/songs/${d.id}/check-audio`, {});
          toast(
            result.ok
              ? t('previewCheckOk', { detail: result.detail || 'OK' })
              : t('previewCheckFail', { detail: result.detail || '—' }),
            result.ok ? 'ok' : 'error'
          );
          state.detail = await api(`/api/songs/${d.id}`);
          if (state.modalOpen) renderModal();
          await loadSongs();
        } catch (err) {
          toast(t('previewCheckFail', { detail: err.message }), 'error');
          checkBtn.disabled = false;
        }
      });
    }
  }

  // ---------------------------------------------------------------------
  // Language switching

  function toggleLang() {
    state.lang = state.lang === 'en' ? 'hu' : 'en';
    safeSet('slagersor.lang', state.lang);
    applyStaticI18n();
    if (state.meta) {
      rebuildMetaControls();
          }
    renderStats();
    renderGlobal();
    LINK_PROVIDERS.forEach(renderLinkSection);
    renderDatabaseManagement();
    renderDatabaseSelect();
    renderSongs();
    updatePagination();
    updateCatalogCount();
    renderBulkBar();
    renderJobsList();
    if (state.activeJobId) {
      const job = state.jobs.find((item) => item.id === state.activeJobId);
      if (job) renderActiveJob(job);
    }
    if (state.modalOpen && state.detail) renderModal();
    syncPlayButtons();
  }

  // ---------------------------------------------------------------------
  // Event wiring

  function bindEvents() {
    const audio = $('#audio');
    state.audio = audio;
    audio.addEventListener('play', () => {
      updatePlayerToggle();
      syncPlayButtons();
    });
    audio.addEventListener('pause', () => {
      updatePlayerToggle();
      syncPlayButtons();
    });
    audio.addEventListener('ended', () => {
      updatePlayerToggle();
      syncPlayButtons();
    });
    audio.addEventListener('timeupdate', updateSeek);
    audio.addEventListener('loadedmetadata', updateSeek);
    audio.addEventListener('durationchange', updateSeek);
    audio.addEventListener('playing', () => {
      state.previewAutoRetryFor = null;
      state.previewRefreshInFlight = null;
    });
    audio.addEventListener('error', () => {
      handleAudioError();
    });

    $('#player-toggle').addEventListener('click', () => {
      if (!state.playerSong || !state.audio) return;
      if (state.audio.paused) {
        state.previewAutoRetryFor = null;
        state.previewRefreshInFlight = null;
        requestPlay();
      } else {
        state.audio.pause();
      }
    });
    $('#player-close').addEventListener('click', closePlayer);
    $('#player-refresh').addEventListener('click', refreshPlayerPreview);
    $('#player-seek').addEventListener('input', (event) => {
      const audioEl = state.audio;
      if (!audioEl) return;
      if (Number.isFinite(audioEl.duration) && audioEl.duration > 0) {
        audioEl.currentTime = (Number(event.target.value) / 100) * audioEl.duration;
      }
    });

    $('#lang-toggle').addEventListener('click', toggleLang);
    $('#refresh-all').addEventListener('click', async () => {
      await Promise.allSettled([refreshAll(), loadJobs(), loadDatabases()]);
    });
    $('#global-sync-btn').addEventListener('click', syncGlobal);
    $('#clips-scan-btn').addEventListener('click', loadClipsSummary);
    $('#clips-redownload-btn').addEventListener('click', queueClipRedownload);
    $('#global-check-btn').addEventListener('click', checkGlobal);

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
    $('#table-import-btn').addEventListener('click', () => $('#table-import-file')?.click());
    $('#table-import-file').addEventListener('change', async (event) => {
      const file = event.target.files?.[0];
      event.target.value = '';
      await importSongTable(file);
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

    // Missing-link sections (Deezer / MusicBrainz / Discogs)
    document.querySelectorAll('[data-provider][data-action]').forEach((button) => {
      button.addEventListener('click', () =>
        runLinkAction(button.dataset.provider, button.dataset.action)
      );
    });

    // Verify panel
    $('#enrich-statuses').addEventListener('change', (event) => {
      const input = event.target.closest('input[type="checkbox"]');
      if (!input) return;
      if (input.checked) state.enrichStatuses.add(input.value);
      else state.enrichStatuses.delete(input.value);
    });
    $('#enrich-start').addEventListener('click', startEnrichFromPanel);
    $('#verify-btn').addEventListener('click', recomputeStatuses);

    // Stats shortcuts
    $('#stats').addEventListener('click', (event) => {
      const btn = event.target.closest('[data-stat-index]');
      if (btn) applyStatFilter(Number(btn.dataset.statIndex));
    });

    // Filters
    const filterSelectMap = {
      'f-status': 'status',
      'f-scope': 'scope',
      'f-genre': 'genre',
      'f-preview': 'preview',
      'f-locked': 'locked',
      'f-link': 'link',
      'f-sort': 'sort',
    };
    for (const [id, key] of Object.entries(filterSelectMap)) {
      const el = document.getElementById(id);
      if (!el) continue;
      el.addEventListener('change', () => {
        state.filters[key] = el.value;
        state.page = 1;
        loadSongs();
      });
    }
    let searchTimer = null;
    $('#f-q').addEventListener('input', (event) => {
      window.clearTimeout(searchTimer);
      const value = event.target.value;
      searchTimer = window.setTimeout(() => {
        state.filters.q = value.trim();
        state.page = 1;
        loadSongs();
      }, 320);
    });
    $('#f-per-page').addEventListener('change', (event) => {
      state.perPage = clampInt(event.target.value, 1, 100, 25);
      state.page = 1;
      loadSongs();
    });
    $('#filters').addEventListener('submit', (event) => event.preventDefault());
    $('#filters-reset').addEventListener('click', () => {
      state.filters = {
        q: '',
        status: '',
        scope: '',
        genre: '',
        preview: '',
        locked: '',
        link: '',
        chart_year: '',
        chart_top: '',
        sort: 'id_asc',
      };
      state.page = 1;
      syncFilterControls();
      loadSongs();
    });

    // Songs table
    const songsBody = $('#songs-body');
    songsBody.addEventListener('change', (event) => {
      const checkbox = event.target.closest('.row-check');
      if (!checkbox) return;
      const id = Number(checkbox.dataset.id);
      if (checkbox.checked) state.selected.add(id);
      else state.selected.delete(id);
      const row = checkbox.closest('tr');
      if (row) row.classList.toggle('selected', checkbox.checked);
      renderBulkBar();
    });
    songsBody.addEventListener('click', (event) => {
      const btn = event.target.closest('[data-action]');
      if (!btn) return;
      const id = Number(btn.dataset.id);
      const song = state.songs.find((item) => item.id === id);
      if (!song) return;
      if (btn.dataset.action === 'play') playSong(song);
      else if (btn.dataset.action === 'edit') openModal(id);
    });
    $('#select-page').addEventListener('change', (event) => {
      const checked = event.target.checked;
      for (const song of state.songs) {
        if (checked) state.selected.add(song.id);
        else state.selected.delete(song.id);
      }
      $$('.row-check', songsBody).forEach((checkbox) => {
        checkbox.checked = checked;
        const row = checkbox.closest('tr');
        if (row) row.classList.toggle('selected', checked);
      });
      renderBulkBar();
    });

    $('#page-prev').addEventListener('click', () => {
      if (state.page > 1) {
        state.page -= 1;
        loadSongs();
        safeScrollTo('#catalog');
      }
    });
    $('#page-next').addEventListener('click', () => {
      if (state.page < state.pages) {
        state.page += 1;
        loadSongs();
        safeScrollTo('#catalog');
      }
    });

    // Bulk actions
    $('#bulk-scope-apply').addEventListener('click', () =>
      bulkApply({ scope: $('#bulk-scope').value })
    );
    $('#bulk-genre-add').addEventListener('click', () =>
      bulkApply({ genres_add: [$('#bulk-genre').value] })
    );
    $('#bulk-genre-remove').addEventListener('click', () =>
      bulkApply({ genres_remove: [$('#bulk-genre').value] })
    );
    $('#bulk-activate').addEventListener('click', () => bulkApply({ active: true }));
    $('#bulk-deactivate').addEventListener('click', () => bulkApply({ active: false }));
    $('#bulk-enrich').addEventListener('click', bulkEnrich);
    $('#bulk-identify').addEventListener('click', bulkIdentify);
    $('#bulk-check-audio').addEventListener('click', bulkCheckAudio);
    $('#bulk-clear').addEventListener('click', () => {
      state.selected.clear();
      renderSongs();
      renderBulkBar();
    });

    // Modal
    $('#modal-close').addEventListener('click', closeModal);
    $('#modal').addEventListener('click', (event) => {
      if (event.target === $('#modal')) closeModal();
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && state.modalOpen) {
        event.preventDefault();
        closeModal();
      }
    });
  }

  // ---------------------------------------------------------------------
  // Boot

  async function init() {
    await loadMeta();
    if (state.meta) rebuildMetaControls();
    applyStaticI18n();
    bindEvents();
    syncFilterControls();
    renderBulkBar();
    loadJobs();
    await Promise.allSettled([loadDatabases(), loadGlobal()]);
    await refreshAll();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
