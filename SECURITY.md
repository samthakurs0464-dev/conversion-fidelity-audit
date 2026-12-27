# Safe handling

Use documents you trust. Document parsing can consume significant CPU and memory. This project has no independent security audit. Avoid exposing its parsers as a public file upload service. PDF extraction uses an optional third-party library and can require substantial memory even for small files.

Comparisons run locally, do not follow document links and do not intentionally write input files. Shell redirection can still truncate a file. Always use a new path for reports. Batch manifests specify local paths and should be treated as trusted input.

Reports can reveal sensitive information. Keep text excerpts off in shared build logs. File counts, positions and feature differences can also be sensitive. The optional PDF reader may issue diagnostic messages on stderr.

If a problem affects security, use private vulnerability reporting in the repository's Security tab when available. Otherwise open a minimal issue asking for a private contact channel, without details that could put users at risk. Do not upload confidential samples.
