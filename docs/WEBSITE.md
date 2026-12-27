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
must be copied exactly from that portal. Do not commit it into the repository.
Add it in **Settings → Secrets and variables → Actions → New repository
secret** with the name `RIOT_VERIFICATION_TOKEN`. The workflow writes that
string to `site/riot.txt` during deployment, without adding a newline. The
published verification URL is:

`https://eliabesantos.github.io/lol-pick-tracker/riot.txt`

After adding or changing the secret, run **Publish product website** manually
to deploy the file. In the Riot Developer Portal, use the GitHub Pages product
URL and verify the corresponding `/riot.txt` address. The GitHub repository
browser URL is not the hosted product website.

## Updating the site

Edit the plain HTML/CSS files in `site/` and push to `main`. The workflow
publishes those files automatically. Downloads point to the latest GitHub
release, so app releases do not require a site edit.
