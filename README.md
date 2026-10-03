# AI Manzill [AI Education Institute]

Website for **AI Manzill**, an AI education institute in Jaipur, served at
[edu.manzill.com](https://edu.manzill.com).

- **Address:** 20, Navdurga Colony, Malviya Nagar, Jaipur, Rajasthan, India
- **Phone:** 0141 6655323

## What's here

A single static page with no build step:

| File | Purpose |
| --- | --- |
| `index.html` | The whole site: content, styles and a few lines of script |
| `CNAME` | Tells GitHub Pages to serve the site at `edu.manzill.com` |
| `.nojekyll` | Makes GitHub Pages serve the files exactly as they are |

To change the wording, programs or contact details, edit `index.html` directly.
The institute's name, address and phone also appear in the `application/ld+json`
block in the `<head>`, which search engines read, so keep them in sync.

## Publishing on GitHub Pages

1. **Settings → Pages**: set Source to **Deploy from a branch**, branch `main`,
   folder `/ (root)`. Pages for a private repository needs GitHub Pro (or a
   Team/Enterprise plan).
2. The custom domain `edu.manzill.com` is read from `CNAME`. When the DNS
   check passes, tick **Enforce HTTPS**.
3. At the DNS provider for `manzill.com`, add a **CNAME** record:
   `edu` → `manzill-surolia.github.io`

To preview locally, run `python3 -m http.server` in this folder and open
<http://localhost:8000>.
