# ABYSS | Avinash Dubey

An ocean-inspired engineering portfolio showcasing iOS development, full-stack software and applied AI.

**[Live portfolio](https://the999-avinash.github.io/portfolio/)** · [LinkedIn](https://www.linkedin.com/in/avinash-dubey-626941261/)

## Features

- Responsive project catalog, credential section and interactive contact disclosures
- CSS 3D perspective, mechanical fish cursor, marine animations and click bubbles
- Keyboard navigation, reduced-motion support and optional ocean effects
- Modular, dependency-free production frontend: HTML, CSS and JavaScript

## Local development

Run `python3 -m http.server 8000` in the repository root and open http://localhost:8000.

## Browser tests

```sh
npm install --no-save --package-lock=false @playwright/test@1.58.2
npx playwright install chromium
npx playwright test tests/portfolio.spec.cjs
```

## Deployment

GitHub Pages uses GitHub Actions to publish the static site from main. The deployment workflow includes the assets directory. Check [Actions](https://github.com/the999-Avinash/portfolio/actions) for current build, test and deployment status.

## Author

[Avinash Dubey](https://github.com/the999-Avinash)
