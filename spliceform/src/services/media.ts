const databaseName = "spliceform-media"
const storeName = "video"

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(databaseName, 1)
    request.onupgradeneeded = () => request.result.createObjectStore(storeName)
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error("Could not open browser media storage."))
  })
}

async function transact<Result>(
  mode: IDBTransactionMode,
  operation: (store: IDBObjectStore) => IDBRequest<Result>,
): Promise<Result> {
  const database = await openDatabase()
  try {
    return await new Promise<Result>((resolve, reject) => {
      const transaction = database.transaction(storeName, mode)
      const request = operation(transaction.objectStore(storeName))
      transaction.oncomplete = () => resolve(request.result)
      transaction.onabort = () => reject(transaction.error ?? new Error("The media operation did not finish."))
    })
  } finally {
    database.close()
  }
}

export async function saveMedia(id: string, file: Blob): Promise<void> {
  await transact("readwrite", (store) => store.put(file, id))
}

export function getMedia(id: string): Promise<Blob | undefined> {
  return transact("readonly", (store) => store.get(id))
}

export async function deleteMedia(id: string): Promise<void> {
  await transact("readwrite", (store) => store.delete(id))
}

export function browserVideoSource(sourceUrl?: string): string | undefined {
  if (!sourceUrl) return undefined
  try {
    const url = new URL(sourceUrl)
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password && /\.(mp4|webm|ogv|mov|m4v)$/i.test(url.pathname)
      ? url.href
      : undefined
  } catch {
    return undefined
  }
}
