export const GITHUB_URL = "https://github.com/binaryCoder-101/contextanvil";
export const docUrl = (path: string) => `${GITHUB_URL}/blob/main/${path}`;

/** The library is not on PyPI yet. Once it is, this becomes `pip install contextanvil`. */
export const INSTALL_COMMAND = `pip install "git+${GITHUB_URL}"`;
