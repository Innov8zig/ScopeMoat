# Provider reference sources

The documents are copyrighted and are not committed (`provider_reference/.gitignore` excludes `sources/`).
Retrieve them from the URLs below and check the sha256 before rebuilding or reviewing a graph.
Retrieved 2026-12-04. Page numbers cited in the graphs are the AWS PDF's printed page numbers, which equal the PDF page index.

| File | Title | Publisher | URL | Bytes | sha256 |
|---|---|---|---|---|---|
| `aws-pci-segmentation-scoping.pdf` | Architecting for PCI DSS Segmentation and Scoping on AWS (whitepaper) | Amazon Web Services | https://d1.awsstatic.com/whitepapers/compliance/architecting-pci-dss-segmentation-scoping-aws.pdf | 5398715 | d7570cef7244f8357129f2328d39dde4a811a2bc616781ac1f620f3876525cb7 |
| `gcp-limiting-pci-scope.html` | Limiting scope of compliance for PCI environments in Google Cloud (Cloud Architecture Center) | Google Cloud | https://docs.cloud.google.com/architecture/limiting-compliance-scope-pci-environments-google-cloud | 364681 | 939b15e31202ca186b6534e03753f6c76e45d22fbadc9b9f3692fff4469d0c95 |
| `gcp-fig3-app-capability.svg` | Figure 3 of the Google page: in-scope applications that are capable of calling out-of-scope services and applications | Google Cloud | image of the page above (`limiting-compliance-scope-pci-environments-google-cloud-app-capability.svg`) | 296475 | 99724fe4083bddb9791eb275248a86d9f0d797ef08cb899d864cc5c218fa65f2 |
| `gcp-fig7-transaction-architecture.svg` | Figure 7 of the Google page: an example architecture for processing tokenized transactions | Google Cloud | image of the page above (`limiting-compliance-scope-pci-environments-google-cloud-transaction-architecture.svg`) | 312769 | 04abd1f0427d1263f3147a80f0ebabecf0708aa3ed3e7a009815f4c20250d036 |

The first two hashes were checked against the expected values before any graph was built; both matched.
