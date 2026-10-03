# AI Education

Website for **AI Education**, served at [edu.manzill.com](https://edu.manzill.com).

- **Institute:** AI Manzill [AI Education Institute]
- **Address:** 20, Navdurga Colony, Malviya Nagar, Jaipur, Rajasthan, India
- **Phone:** 0141 6655323

## What's here

A single static page with no build step:

| File | Purpose |
| --- | --- |
| `index.html` | The whole site: content, styles and a few lines of script |
| `CNAME` | Records the custom domain `edu.manzill.com` (it must also be set in the Pages settings, see below) |
| `.nojekyll` | Makes GitHub Pages serve the files exactly as they are |

To change the wording, programs or contact details, edit `index.html` directly.
The name, address and phone also appear in the `application/ld+json` block in
the `<head>`, which search engines read, so keep them in sync.

## Publishing on GitHub Pages

These steps follow GitHub's official documentation, in GitHub's recommended order.

1. **Verify `manzill.com` (recommended first).** Click your profile picture →
   **Settings → Pages → Add a domain**, enter `manzill.com`, add the DNS TXT record
   GitHub shows, then click **Verify**. Keep the TXT record in place. Verification
   also covers immediate subdomains such as `edu.manzill.com`.
   [Verifying your custom domain](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages#verifying-a-domain-for-your-user-site)
2. **Turn on Pages.** In this repository, go to **Settings → Pages → Build and deployment**,
   set Source to **Deploy from a branch**, choose `main` and `/ (root)`, then **Save**.
   Pages for a private repository needs GitHub Pro (or Team / Enterprise Cloud).
   [Publishing from a branch](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site#publishing-from-a-branch)
3. **Add the custom domain.** On the same page, under **Custom domain**, enter
   `edu.manzill.com` and click **Save**. The `CNAME` file alone does not set the domain.
4. **Add the DNS record** at the DNS provider for `manzill.com`: a **CNAME** record
   `edu` → `manzill-surolia.github.io`. Don't include the repository name, don't point
   it at `manzill.com`, and don't add wildcard (`*.manzill.com`) records.
   [Configuring a subdomain](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site#configuring-a-subdomain)
5. **Check it:** `dig edu.manzill.com +nostats +nocomments +nocmd` should show a CNAME
   to `manzill-surolia.github.io`. DNS changes can take up to 24 hours to propagate.
6. **Enforce HTTPS.** Tick **Enforce HTTPS** in the Pages settings. It can take up to
   24 hours before the option is available.
   [Securing your site with HTTPS](https://docs.github.com/en/pages/getting-started-with-github-pages/securing-your-github-pages-site-with-https)

To preview locally, run `python3 -m http.server` in this folder and open
<http://localhost:8000>.
