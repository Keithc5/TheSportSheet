/* Rugby club crests for editorial fixture identification; remote images remain on official league/CDN hosts.
 * Verified 2026-12-27:
 * URC: https://www.unitedrugby.com/?lang=en (club footer, 16 loaded images)
 * PREM: https://www.premrugby.com/clubs/sale-sharks/standings (club header, 10 loaded images; 320px srcset)
 * Top 14: https://top14.lnr.fr/classement (14 loaded standings images)
 * No fuzzy name matches, no invented crests. Unknown teams keep a generic rugby icon.
 */
(function(root){
  'use strict';
  const clubs=[
  [
    "Benetton",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Benetton-Rugby-1.svg",
    "Benetton Rugby"
  ],
  [
    "Bulls",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Vodacom.svg",
    "Vodacom Bulls",
    "Blue Bulls"
  ],
  [
    "Cardiff Rugby",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Cardiff-Rugby-1.svg",
    "Cardiff",
    "Cardiff Blues"
  ],
  [
    "Connacht",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Connacht.svg",
    "Connacht Rugby"
  ],
  [
    "Dragons",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Dragons-1.svg",
    "Dragons RFC"
  ],
  [
    "Edinburgh",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Edinburgh-1.svg",
    "Edinburgh Rugby"
  ],
  [
    "Glasgow Warriors",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Glasgow-Warriors-1.svg",
    "Glasgow"
  ],
  [
    "Leinster",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Leinster.svg",
    "Leinster Rugby"
  ],
  [
    "Lions",
    "https://www.unitedrugby.com/wp-content/uploads/2026/09/Lions.svg",
    "10bet Lions",
    "Emirates Lions"
  ],
  [
    "Munster",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Munster-Rugby.svg",
    "Munster Rugby"
  ],
  [
    "Ospreys",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Ospreys-1.svg",
    "The Ospreys"
  ],
  [
    "Scarlets",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Scarlets-1.svg"
  ],
  [
    "Sharks",
    "https://www.unitedrugby.com/wp-content/uploads/2026/09/HollywoodbetsSharks_Dark-1.svg",
    "Hollywoodbets Sharks"
  ],
  [
    "Stormers",
    "https://www.unitedrugby.com/wp-content/uploads/2025/08/Stormers.svg",
    "DHL Stormers"
  ],
  [
    "Ulster",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Ulster-1.svg",
    "Ulster Rugby"
  ],
  [
    "Zebre",
    "https://www.unitedrugby.com/wp-content/uploads/2025/05/Zebre-Parma-1.svg",
    "Zebre Parma"
  ],
  [
    "Bath",
    "https://media-cdn.incrowdsports.com/f4d9a293-9086-41bf-aa1b-c98d1c62fe3b.png?format=webp&width=320",
    "Bath Rugby"
  ],
  [
    "Bristol Bears",
    "https://media-cdn.incrowdsports.com/714ab764-0396-4c96-80df-4013a723d172.png?format=webp&width=320",
    "Bristol"
  ],
  [
    "Exeter Chiefs",
    "https://media-cdn.incrowdsports.com/794f9439-1dd5-47e1-bd74-655d63c1b505.png?format=webp&width=320",
    "Exeter"
  ],
  [
    "Gloucester",
    "https://media-cdn.incrowdsports.com/57109498-ebce-4d81-949a-c0bd84420813.png?format=webp&width=320",
    "Gloucester Rugby"
  ],
  [
    "Harlequins",
    "https://media-cdn.incrowdsports.com/ff7fb9b3-4a02-4407-b075-1d125962ce21.png?format=webp&width=320",
    "Quins"
  ],
  [
    "Leicester Tigers",
    "https://media-cdn.cortextech.io/a4776d83-dbbc-4e46-b12d-aaa2c88fac9b.png?format=webp&width=320",
    "Leicester"
  ],
  [
    "Newcastle Red Bulls",
    "https://media-cdn.incrowdsports.com/7fc9ef97-88f9-4353-8dff-ec260bac23ad.png?format=webp&width=320",
    "Newcastle",
    "Newcastle Falcons"
  ],
  [
    "Northampton Saints",
    "https://media-cdn.incrowdsports.com/45fedf62-349b-46af-a6c9-2504dd82ee8c.png?format=webp&width=320",
    "Northampton"
  ],
  [
    "Sale Sharks",
    "https://media-cdn.incrowdsports.com/07a5c9e0-9974-43e8-a772-bb72097702d6.png?format=webp&width=320",
    "Sale"
  ],
  [
    "Saracens",
    "https://media-cdn.incrowdsports.com/17733469-fa47-4bee-bb7e-2e8c36a26e8b.png?format=webp&width=320"
  ],
  [
    "Bayonne",
    "https://cdn.lnr.fr/club/bayonne/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Aviron Bayonnais"
  ],
  [
    "Bordeaux-Begles",
    "https://cdn.lnr.fr/club/bordeaux-begles/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Union Bordeaux-Bègles",
    "Bordeaux",
    "UBB"
  ],
  [
    "Castres Olympique",
    "https://cdn.lnr.fr/club/castres/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Castres"
  ],
  [
    "Clermont Auvergne",
    "https://cdn.lnr.fr/club/clermont/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "ASM Clermont",
    "ASM Clermont Auvergne",
    "Clermont"
  ],
  [
    "La Rochelle",
    "https://cdn.lnr.fr/club/la-rochelle/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Stade Rochelais"
  ],
  [
    "Lyon",
    "https://cdn.lnr.fr/club/lyon/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "LOU Rugby",
    "Lyon OU"
  ],
  [
    "Montpellier",
    "https://cdn.lnr.fr/club/montpellier/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Montpellier Hérault Rugby"
  ],
  [
    "Pau",
    "https://cdn.lnr.fr/club/pau/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Section Paloise"
  ],
  [
    "Perpignan",
    "https://cdn.lnr.fr/club/perpignan/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "USA Perpignan",
    "USAP"
  ],
  [
    "RC Vannes",
    "https://cdn.lnr.fr/club/vannes/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Vannes"
  ],
  [
    "Racing 92",
    "https://cdn.lnr.fr/club/racing-92/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d"
  ],
  [
    "Stade Francais",
    "https://cdn.lnr.fr/club/paris/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Stade Français Paris"
  ],
  [
    "Toulon",
    "https://cdn.lnr.fr/club/toulon/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "RC Toulon"
  ],
  [
    "Toulouse",
    "https://cdn.lnr.fr/club/toulouse/photo/logo.8206c50760a4b8d710981ac3cd2abfbbfc50e03d",
    "Stade Toulousain"
  ]
];
  const normalise=value=>String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  const lookup=new Map();
  for(const [name,url,...aliases] of clubs)for(const alias of [name,...aliases])lookup.set(normalise(alias),url);
  const isRugby=e=>e&&(/^rugby(?:-|$)/.test(String(e.category||''))||e.sport==='Rugby');
  function match(e){
    if(!isRugby(e))return null;
    const names=String(e.name||'').split(/\s+(?:vs\.?|v\.?|@|at|versus)\s+/i);
    if(names.length!==2||names.some(n=>!n.trim()))return null;
    return names.map(name=>({name:name.trim(),logo:lookup.get(normalise(name))||''}));
  }
  function crest(team,escape){
    const fallback='<span class="rugby-crest-fallback epl-fallback" aria-hidden="true"'+(team.logo?' hidden':'')+'>🏉</span>';
    return team.logo?'<img class="rugby-crest" src="'+escape(team.logo)+'" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.hidden=true;this.nextElementSibling.hidden=false">'+fallback:fallback;
  }
  const api={match,crest,isRugby};
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root)root.SportSheetRugbyBadges=api;
})(typeof window==='object'?window:null);
