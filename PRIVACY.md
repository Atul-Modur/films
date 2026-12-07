# Privacy policy: Curious Minute pipeline

_Last updated: December 7, 2026_

This is a personal tool. It is used by one person, the owner of the Curious Minute YouTube
channel, to make and upload videos to that channel. It has no other users, and nobody else can sign in to it.

## What it accesses
When the channel owner signs in with Google, the tool asks for permission to:
- upload videos to the owner's own YouTube channel (`youtube.upload`)
- read the channel's own videos and their privacy status (`youtube.readonly`)
- read view and watch-time statistics for the channel's own videos (`yt-analytics.readonly`)

## How the data is used
- Videos the tool makes are uploaded to the owner's channel.
- Statistics are used only to decide which topics to make next and to show the owner a status dashboard.
- Public video search results (via an API key) are used only to spot trending topics.

## Storage and sharing
- The sign-in token and statistics are stored only in the owner's private storage (encrypted
  GitHub storage and the owner's own password-protected dashboard).
- No data is sold, shared with or transferred to anyone else, and none is used for advertising.
- The owner can revoke access at any time at https://myaccount.google.com/permissions, and
  deleting the repository's `state` branch removes all stored data.

The tool's use of information received from Google APIs follows the
[Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy),
including the Limited Use requirements. Its use of YouTube API Services follows the
[YouTube Terms of Service](https://www.youtube.com/t/terms) and the
[Google Privacy Policy](https://policies.google.com/privacy).

## Contact
Open an issue at https://github.com/Atul-Modur/films/issues.
