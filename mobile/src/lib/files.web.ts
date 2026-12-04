// Web build (testing): blob URIs live as long as the tab; nothing to copy. After a reload they are gone.
export async function keepFile(uri: string): Promise<string> { return uri; }
export async function dropFile(): Promise<void> {}
export async function fileReadable(uri: string): Promise<boolean> {
  try {
    return (await fetch(uri)).ok;
  } catch {
    return false;
  }
}
