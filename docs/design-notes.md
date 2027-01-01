# JobScope 1.2 — Product design notes

## Research
- [Linear: A calmer interface for a product in motion](https://linear.app/now/behind-the-latest-design-refresh) highlights consistent navigation, more compact controls, and selective visual hierarchy in information-dense software.
- [IBM Carbon: data tables](https://www.carbondesignsystem.com/building-blocks/core/components/data-table/guidelines) emphasizes keeping search, filtering and global actions together and helping readers scan rows.
- [Atlassian: color foundations](https://atlassian.design/foundations/color/) and [design tokens](https://atlassian.design/foundations/design-tokens) distinguish neutral surfaces from semantic colors, and encourage consistent reusable styles.

These are design principles, not a claim that JobScope is affiliated with or copies these products.

## Decisions
1. Remove the marketing-style hero, large decorative graphics, and rainbow status cards. An operational dashboard should prioritize the job search.
2. Use a warm neutral theme with one evergreen accent. Important text and main action colors have at least 4.8:1 contrast on their tested backgrounds.
3. Put a public-link import field directly on Overview. One request moves the user into Preflight and populates the report.
4. Keep the input and editable save form together. Collapse lengthy posting text and the eligibility preference panel after analysis, and reveal source evidence on demand. The evidence is still available, but doesn't overwhelm the report.
5. Use a compact, searchable application table. Export, search, and filters are in the same toolbar. Row hover and clear text labels aid scanning.
6. Remember the current screen after refresh and non-sensitive profile preferences locally. No extra account is required.
7. Preserve local SQLite data, the URL importer, the optional AI integration and tests.

## Verification
42 Python tests and 2 JavaScript regressions passed. Static UI checks verify unique IDs and that required controls exist. Color pairs for body text, primary button and status labels were measured. The full redesigned visual flow has not been rendered in the build environment because the local browser is unavailable; review on Windows after updating.
