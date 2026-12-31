export const GITHUB_URL = "https://github.com/binaryCoder-101/contextanvil";
export const PYPI_URL = "https://pypi.org/project/contextanvil/";
export const fileUrl = (path: string) => `${GITHUB_URL}/blob/main/${path}`;

/** A page of the documentation website, built from docs/ (mkdocs.yml). */
export const docUrl = (page = "") =>
  `https://binarycoder-101.github.io/contextanvil/${page && `${page}/`}`;

export const INSTALL_COMMAND = "pip install contextanvil";
