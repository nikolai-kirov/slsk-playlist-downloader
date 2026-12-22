# Architecture decision record · 2026-12-21

One loopback FastAPI process owns the SQLite writer and serves compiled React from the same origin. A background worker survives browser closure. Short TanStack Query polling avoids a second authenticated channel. The single transfer lane keeps peer load low and makes staged file attribution deterministic. Keep normalized tracks, candidate scoring, download transport and publication separate. A hosted client would need user isolation and an authenticated local agent before changing this trust boundary.

## Transport choice

Use [slskd 0.26.2](https://github.com/slskd/slskd/releases/tag/0.26.2) as an isolated child. [Configuration](https://github.com/slskd/slskd/blob/0.26.2/docs/config.md) supports loopback binding, X-API-Key and environment credentials. Generate independent web and API secrets for each run. Keep remote configuration off. The peer listener is separate from HTTP. No default shares.

Under /api/v0 use GET [server](https://github.com/slskd/slskd/blob/0.26.2/src/slskd/Core/API/Controllers/ServerController.cs) for isLoggedIn. POST [searches](https://github.com/slskd/slskd/blob/0.26.2/src/slskd/Search/API/Controllers/SearchesController.cs) with searchText, GET searches/{id}/responses, DELETE searches/{id}. POST [transfers/downloads/{username}](https://github.com/slskd/slskd/blob/0.26.2/src/slskd/Transfers/API/Controllers/TransfersController.cs) with an array of filename/size pairs. Inspect enqueued even on HTTP 201. GET or DELETE the same path suffixed by /{id}. Recheck DTOs on upgrades.

[Socket-level Soulseek.NET](https://github.com/jpdillingham/Soulseek.NET) (GPL-3.0) gives finer events but needs a .NET host and our own connection and transfer lifecycle. [Sockseek](https://github.com/fiso64/sockseek), previously slsk-batchdl, has overlapping playlist, ranking and queue policies. Both Sockseek and slskd are AGPL-3.0. Separate installation keeps upstream replaceable. Distribution requires license notices and corresponding source compliance, including network source obligations for modified AGPL services. Review combined-work licensing before shipping.

## Metadata boundaries

* [Spotify changes](https://developer.spotify.com/business/documentation/web-api/references/changes/december-2026) correct earlier ownership guidance. Visibility, tier and OAuth authorization matter. Recheck scopes and platform terms before enabling playlist items or album tracks. Do not scrape restricted content.
* [YouTube playlistItems.list](https://developers.google.com/youtube/v3/docs/playlistItems/list) accepts a project key for public playlists, OAuth for private resources. Follow nextPageToken, maxResults 50. Titles may be ambiguous. [yt-dlp](https://github.com/yt-dlp/yt-dlp) has flat playlist extraction but changing site behavior and binary dependencies with licenses beyond the source Unlicense. Prefer official metadata.
* [TIDAL](https://developer.tidal.com/documentation/api-sdk/api-sdk-authorization) uses OAuth, client credentials for catalog and PKCE for user flows. [Official web SDK](https://github.com/tidal-music/tidal-sdk-web) is Apache-2.0. [python-tidal](https://github.com/EbbLabs/python-tidal) is maintained but unofficial, LGPL-3.0. Verify endpoint access and terms with registered apps first.
* [FFmpeg](https://ffmpeg.org/legal.html) varies from LGPL to GPL or nonredistributable by build. Use external binaries. [Mutagen](https://mutagen.readthedocs.io/en/latest/) is GPL-2.0-or-later, compatible with Python 3.13. Plan GPL-compatible distribution with source and notices. No upstream media rights are implied.

## Release and verification constraints

The [pinned license](https://github.com/slskd/slskd/blob/0.26.2/LICENSE) includes Section 7 additional terms. Preserve upstream notices and startup attribution. Any conveyance must account for the complete LICENSE in the root and executable directories, source availability, identification and branding conditions. The install script downloads from upstream directly. Do not ship a repackaged binary without a fresh review.

Python protocols separate providers from the queue. SQLite stores JSON snapshots keyed by job UUID for a small local collection. A persistent batch UUID and insertion order drive exports. The UI polls once per second. Native form controls with Tailwind and Lucide cover this slice without a component generator. Validate every selected source with restricted file-only demuxing, full audio decode and Mutagen before exclusive-create publication. Matching defaults to title 40, artist 30, duration 20 and album 10, renormalized for missing evidence. Reject conflicting version qualifiers before ranking. No score proves identity.

A private temporary directory per daemon session separates partial transfers from the library. Loopback and Host, Origin and custom header checks address browser cross-origin writes. Local processes remain trusted. Folder selection grants write access to that folder. Browser URLs are parsed for playlist IDs only and never fetched directly. Before broader release, test reparse points, crash cleanup, resource exhaustion, daemon orphan prevention, library collisions and keyring failures on Windows.

## Search timing · 2026-12-22

In [slskd 0.26.2 SearchService](https://github.com/slskd/slskd/blob/0.26.2/src/slskd/Search/SearchService.cs), counts update before peer files are persisted. Wait for isComplete and endedAt before reading responses. Use a 15-second idle timeout and request cancellation after about 30 seconds, allowing five more polls to finalize. A stalled finalization is a failed attempt. Retry a completed search with the format appended only when no candidate reaches review and a specific format is selected. Persist aggregate diagnostics per attempt without an additional copy of peer names or remote paths.

The [slskd request mapper](https://github.com/slskd/slskd/blob/0.26.2/src/slskd/Search/API/DTO/SearchRequest.cs#L114) forwards searchTimeout unchanged despite the seconds label in its comment. [Soulseek.NET 10.0.2](https://github.com/jpdillingham/Soulseek.NET/blob/10.0.2/src/Options/SearchOptions.cs#L53) uses milliseconds. Send 15,000 on each attempt. The local polling deadline remains in seconds.


## Playlist previews · 2026-12-22

Public Music links first use ytmusicapi 1.12.4 for structured metadata. yt-dlp 2026.12.12 reads flat playlists for ordinary YouTube links and as the Music fallback. Only validated IDs reach the readers. The optional official API is tried last. Readers operate on metadata only. Verify unofficial reader behavior and platform terms before release.

Preserve repeated entries and provider positions where available, using returned order otherwise. Try another reader when the reported total exceeds the row count. Keep the longest partial result with a warning instead of merging potentially different lists. A matching count cannot prove completeness. The preview list carries provider and warning information on its first row. The UI caches responses in memory for two minutes and keeps edits separate. Only selected tracks enter the queue.
