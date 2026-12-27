# Product website

The public product website is a dependency-free static site in `site/`. GitHub
Pages publishes it over HTTPS; the website does not add an app backend, account
system, analytics, or database.

## Pages setup

1. In the repository, open **Settings → Pages**.
2. Under **Build and deployment**, choose **GitHub Actions** as the source.
3. Push a change under `site/` to `main`, or run **Publish product website**
   manually from the Actions tab.
4. GitHub Pages will publish the site at
   `https://eliabesantos.github.io/lol-pick-tracker/`.

The workflow deploys only from `main`. It uses the official Pages artifact and
deployment actions and does not require a build tool or npm install.

## Riot site verification

The verification string is unique to the Riot Developer Portal application and
must match the value shown there exactly. The workflow publishes the repository
root `riot.txt` file to `site/riot.txt`, removing line endings. Because Riot
requires this value to be publicly accessible, the file itself is public. If
the root file is absent, the workflow can use the `RIOT_VERIFICATION_TOKEN`
repository secret instead. The published verification URL is:

`https://eliabesantos.github.io/lol-pick-tracker/riot.txt`

After changing the root file or secret, run **Publish product website** from
the Actions tab or push a change under `site/` to `main`. In the Riot Developer
Portal, enter the GitHub Pages product URL without a trailing slash so the
verification address ends in exactly `/riot.txt`. The GitHub repository
browser URL is not the hosted product website.

## Updating the site

Edit the plain HTML/CSS files in `site/` and push to `main`. The workflow
publishes those files automatically. Downloads point to the latest GitHub
release, so app releases do not require a site edit.
