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
