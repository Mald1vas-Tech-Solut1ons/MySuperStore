/** JSON-LD pronto para <script>: "<" escapado para nenhum texto da loja fechar a tag. */
export const jsonLd = (data: unknown) => ({ __html: JSON.stringify(data).replace(/</g, "\\u003c") });

/** Texto corrido, sem quebras, cortado para a descrição do Google. */
export const plain = (text: string, max = 160) => {
  const t = text.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
  return t.length > max ? `${t.slice(0, max - 1).trimEnd()}…` : t;
};
