/**
 * retorna entradas de docs que não existem no srcDir.
 * existsFn é injetável para facilitar testes.
 */
export function findMissingDocs(docs, existsFn) {
  return (docs ?? []).filter((d) => d.public !== false && !existsFn(d.file))
}
