// Testi e numeri che "girano" e si fermano. Condiviso: Base.astro, gare/[slug].astro, gara.html.
// Pagine "database" (sidebar): solo marchio ed etichette delle statistiche.
// Altrove: tutto tranne paragrafi, testi lunghi, contatori .db-n e mappa.
// window.brdGira(elemento) anima tutto il testo di un elemento (es. risposta FAQ).
(function () {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || !window.IntersectionObserver) return;
    var ESCLUSI = 'p,script,style,noscript,select,textarea,svg,pre,code,footer,.db-n,.leaflet-container,.no-decode';
    var MAIUSC = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', MINUSC = 'abcdefghijklmnopqrstuvwxyz', CIFRE = '0123456789';
    var FRATELLI = '.bar-stage-link,.bar-route-link,.series-nav-link';
    var fratello = false;
    try { fratello = sessionStorage.getItem('brd-fratello') === '1'; sessionStorage.removeItem('brd-fratello'); } catch (e) {}
    document.addEventListener('click', function (e) {
        if (e.target.closest && e.target.closest(FRATELLI)) { try { sessionStorage.setItem('brd-fratello', '1'); } catch (x) {} }
    });
    var fatti = new WeakSet(), originali = new WeakMap(), turni = new WeakMap();

    function caso(c) {
        var set = /[0-9]/.test(c) ? CIFRE : /[A-Z]/.test(c) ? MAIUSC : /[a-z]/.test(c) ? MINUSC : null;
        return set ? set[Math.floor(Math.random() * set.length)] : c;
    }

    function gira(nodo, ripeti) {
        if (fatti.has(nodo) && ripeti !== true) return;
        fatti.add(nodo);
        var testo = originali.has(nodo) ? originali.get(nodo) : nodo.nodeValue;
        originali.set(nodo, testo);
        var turno = (turni.get(nodo) || 0) + 1;
        turni.set(nodo, turno);
        var scritto = testo, inizio = null, ultimo = 0;
        function scrivi(p) {
            var fermi = Math.floor(p * testo.length);
            scritto = testo.slice(0, fermi) + Array.from(testo.slice(fermi), caso).join('');
            nodo.nodeValue = scritto;
        }
        scrivi(0);
        requestAnimationFrame(function passo(t) {
            if (turni.get(nodo) !== turno || nodo.nodeValue !== scritto) return; // aggiornato da altri: non sovrascrivere
            if (inizio === null) inizio = t;
            var p = Math.min((t - inizio) / 650, 1);
            if (p === 1) { nodo.nodeValue = testo; originali.delete(nodo); return; }
            if (t - ultimo > 40) { ultimo = t; scrivi(p); }
            requestAnimationFrame(passo);
        });
    }

    var inAttesa = new WeakMap();
    var vista = new IntersectionObserver(function (voci) {
        voci.forEach(function (v) {
            if (!v.isIntersecting) return;
            vista.unobserve(v.target);
            (inAttesa.get(v.target) || []).forEach(function (n) { gira(n); });
            inAttesa.delete(v.target);
        });
    });

    function cerca(radice) {
        var lista = [];
        if (radice.nodeType === 3) lista.push(radice);
        else {
            var w = document.createTreeWalker(radice, NodeFilter.SHOW_TEXT);
            while (w.nextNode()) lista.push(w.currentNode);
        }
        lista.forEach(function (nodo) {
            var el = nodo.parentElement, t = nodo.nodeValue.trim();
            // Passando tra categorie/tappe/edizioni della stessa gara, in topbar solo distanza, D+ e data
            if (el && fratello && el.closest('.top-bar') && !el.closest('.bstat-v')) return;
            if (!el || fatti.has(nodo) || !t || t.length > 60 || !/[A-Za-z0-9]/.test(t) || el.closest(ESCLUSI)) return;
            var r = el.getBoundingClientRect();
            // Già a schermo: parte subito, prima del disegno (niente lampo del testo finale)
            if (r.width && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth) return gira(nodo);
            var coda = inAttesa.get(el) || [];
            coda.push(nodo);
            inAttesa.set(el, coda);
            vista.unobserve(el);
            vista.observe(el);
        });
    }

    window.brdGira = function (radice) {
        var w = document.createTreeWalker(radice, NodeFilter.SHOW_TEXT);
        while (w.nextNode()) if (w.currentNode.nodeValue.trim()) gira(w.currentNode, true);
    };

    function avvia() {
    if (document.querySelector('.sidebar[data-sezione="database"]')) {
        var parti = function () { document.querySelectorAll('.sidebar .brand, .sidebar .db-l').forEach(cerca); };
        if (document.querySelector('.sidebar[data-attendi]')) window.addEventListener('brd-libera', parti, { once: true });
        else parti();
        return;
    }
    cerca(document.body);
    // Dati che arrivano dopo (statistiche della gara): solo nei primi secondi
    var nuovi = new MutationObserver(function (m) {
        m.forEach(function (x) { x.addedNodes.forEach(cerca); });
    });
    nuovi.observe(document.body, { childList: true, subtree: true });
    setTimeout(function () { nuovi.disconnect(); }, 5000);
    }

    // In inglese le traduzioni arrivano con gli script di pagina: si parte dopo, sul testo già tradotto
    var lingua = null;
    try { lingua = localStorage.getItem('brd-lang'); } catch (e) {}
    if (lingua && lingua !== 'it' && document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () { requestAnimationFrame(avvia); });
    } else avvia();
})();
