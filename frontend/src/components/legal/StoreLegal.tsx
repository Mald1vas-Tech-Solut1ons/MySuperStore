"use client";

import type { ReactNode } from "react";
import { SiteFooter } from "@/components/storefront/SiteFooter";
import { SiteHeader } from "@/components/storefront/SiteHeader";
import { useStore } from "@/components/StoreProvider";
import { type Brand, legalDocumentLabel, whatsappLink } from "@/config/brand";

function Shell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-atelie-wall font-atelie text-atelie-ink">
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-grow px-4 py-14 sm:px-6">
        <h1 className="font-serif text-4xl sm:text-5xl">{title}</h1>
        <div className="mt-8 space-y-8 text-[15px] leading-relaxed text-atelie-ink/80">{children}</div>
      </main>
      <SiteFooter />
    </div>
  );
}

const Block = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="space-y-3">
    <h2 className="font-serif text-2xl text-atelie-ink">{title}</h2>
    {children}
  </section>
);

const List = ({ items }: { items: string[] }) => (
  <ul className="list-disc space-y-1.5 pl-5">{items.map((i) => <li key={i}>{i}</li>)}</ul>
);

// Só mostra o que a loja preencheu no painel.
function Contact({ brand }: { brand: Brand }) {
  const { legal } = brand;
  const whats = whatsappLink(brand, "Olá! Tenho uma dúvida sobre os termos da loja.");
  const link = "text-atelie-clay underline underline-offset-4";
  return (
    <div className="space-y-1">
      <p>{[legal.name || brand.fullName, legalDocumentLabel(legal.document), legal.address].filter(Boolean).join(" · ")}</p>
      {legal.email && <p><a className={link} href={`mailto:${legal.email}`}>{legal.email}</a></p>}
      {whats && <p><a className={link} href={whats} target="_blank" rel="noopener noreferrer">Falar no WhatsApp</a></p>}
    </div>
  );
}

export function StoreTerms() {
  const { brand, catalogOnly } = useStore();
  return (
    <Shell title="Termos de uso, trocas e devoluções">
      <Block title="Sobre este site">
        <p>Este é o site oficial da loja {brand.fullName}. Ao navegar, criar uma conta ou comprar aqui, você concorda com estes termos.</p>
      </Block>
      {catalogOnly ? (
        <Block title="Produtos e pedidos">
          <p>Este site apresenta os produtos da loja. Preço, disponibilidade, pagamento e entrega são combinados diretamente no atendimento.</p>
        </Block>
      ) : (
        <>
          <Block title="Pedidos, preços e pagamento">
            <p>O preço, o frete e as formas de pagamento aparecem antes de você confirmar o pedido. A compra é confirmada depois da aprovação do pagamento.</p>
          </Block>
          <Block title="Entrega">
            <p>O prazo e o valor do frete são calculados pelo CEP e mostrados no fechamento do pedido. Você acompanha o andamento em “Meus pedidos”.</p>
          </Block>
          <Block title="Arrependimento em até 7 dias">
            <p>Você pode desistir da compra em até 7 dias corridos depois de receber o produto, sem precisar explicar o motivo, como prevê o artigo 49 do Código de Defesa do Consumidor. O valor pago, incluindo o frete, é devolvido. Para pedir, fale com a loja pelos contatos abaixo.</p>
          </Block>
          <Block title="Produto com defeito">
            <p>Se o produto tiver defeito, avise a loja em até 30 dias (produtos não duráveis) ou 90 dias (produtos duráveis) depois do recebimento, conforme o artigo 26 do Código de Defesa do Consumidor.</p>
          </Block>
        </>
      )}
      <Block title="Contato"><Contact brand={brand} /></Block>
    </Shell>
  );
}

export function StorePrivacy() {
  const { brand, catalogOnly } = useStore();
  return (
    <Shell title="Política de privacidade">
      <Block title="Dados que usamos">
        <List items={[
          "Cadastro: nome, e-mail, telefone e CPF ou CNPJ, quando você cria uma conta.",
          ...(catalogOnly ? [] : ["Pedido: endereço de entrega e histórico de compras.", "Pagamento: processado pela instituição de pagamento Efí. O número do cartão não fica guardado neste site."]),
          "Login com Google: nome, e-mail e foto do perfil, se você escolher entrar assim.",
          "Segurança da conta: data, endereço IP e aparelho usado em cada acesso à conta.",
          "Movimento do site: páginas vistas e site de origem, sem identificar quem visita.",
        ]} />
      </Block>
      <Block title="Para que usamos">
        <List items={[
          ...(catalogOnly ? [] : ["Processar, entregar e dar suporte aos seus pedidos."]),
          "Proteger sua conta e evitar fraudes.",
          "Cumprir obrigações legais e fiscais.",
          "Entender quais produtos despertam mais interesse, em números gerais.",
        ]} />
      </Block>
      <Block title="Com quem compartilhamos">
        <p>Seus dados não são vendidos. Eles são usados pela loja, pela plataforma MySuperStore, que mantém este site no ar, {catalogOnly ? "" : "pela instituição de pagamento, pela transportadora do seu pedido "}e por autoridades, quando a lei exige.</p>
      </Block>
      <Block title="Por quanto tempo guardamos">
        <p>Dados de pedidos ficam guardados pelo prazo exigido por lei. O histórico de acessos à conta é apagado depois de cerca de seis meses.</p>
      </Block>
      <Block title="Seus direitos">
        <p>Pela Lei Geral de Proteção de Dados, você pode pedir acesso, correção, cópia ou exclusão dos seus dados, exceto os que a lei manda guardar. Fale com a loja pelos contatos abaixo.</p>
      </Block>
      <Block title="Contato"><Contact brand={brand} /></Block>
    </Shell>
  );
}
