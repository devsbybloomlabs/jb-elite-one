// Web build (testing): blob URIs live as long as the tab; nothing to copy.
export async function keepFile(uri: string): Promise<string> { return uri; }
export async function dropFile(): Promise<void> {}
