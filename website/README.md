# SSH Manager landing page

Standalone HTML and CSS, with local image assets. No build tools, JavaScript, tracking, or external fonts required.

Preview from the repository root:

```sh
python3 -m http.server 8080 --directory website
```

Open http://localhost:8080. Alternatively, open `index.html` directly in your browser.

GitHub Actions publishes `website/` through `.github/workflows/website.yml` when website changes reach `main`. Enable GitHub Pages with GitHub Actions as the source and set the custom domain to `sshmanager.dev` in repository Settings → Pages. The workflow can also be run manually.

Download links target the verified v1.0.2 GitHub release. Update the version label, platform links, release notes, and checksum URL together when a new release ships. The demo GIF contains five captures of the running macOS app with fictional connections: group browsing, inline editing, Command+S saving, and search. It loops every 12 seconds. The static workspace image is used when the browser requests reduced motion. Both assets contain sample data, not a personal SSH config.

Author: Nirav Sutariya. Licensed under the repository's MIT license.

The 28-second H.264 demo (`assets/ssh-manager-demo.mp4`) adds animated titles, gentle zooms, fades, and feature captions to the app captures. It has no audio and uses fictional connections.

## Search and AI discovery

The page includes a canonical URL, descriptive title and copy, social previews, and JSON-LD describing the application, maintainer, and website. Structured data reflects visible product facts; no ratings or reviews are invented. Update the software version, download URLs, requirements, and `llms.txt` when release details change.

- `robots.txt` allows compliant crawlers to read the public site and declares `sitemap.xml`. This includes search crawlers and AI crawlers; it does not grant access to private app data.
- `sitemap.xml` lists the canonical homepage. Add future public HTML pages here. Do not add hash anchors or fabricated modification dates.
- `llms.txt` is an optional factual summary, not a standard indexing requirement or guaranteed recommendation mechanism.
- The requested keywords meta tag is included, but Google does not use it for ranking. Useful visible text and crawl access matter more.

After publishing, verify `https://sshmanager.dev/` in Google Search Console and Bing Webmaster Tools, submit `https://sshmanager.dev/sitemap.xml`, and request homepage indexing. These account-verification steps are separate from deployment. Search engines decide whether and when to index; metadata cannot guarantee rankings or AI citations.

Cloudflare currently uses DNS-only records. If proxying or bot protections are enabled later, confirm that public search crawlers can fetch the site without a challenge. Keep GitHub Pages set to GitHub Actions to avoid publishing the root README again.
