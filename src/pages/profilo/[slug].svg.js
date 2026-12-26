import { profili, profiloSvg } from '../../lib/profilo.js';

export const getStaticPaths = () => [...profili.keys()].map((slug) => ({ params: { slug } }));

export const GET = ({ params }) =>
  new Response(profiloSvg(params.slug), { headers: { 'Content-Type': 'image/svg+xml' } });
