// Applies the saved colour theme before first paint (external file so the CSP needs no unsafe-inline).
(function(){try{var t=localStorage.getItem("nexsight-theme")||"dark";document.documentElement.classList.add(t)}catch(e){document.documentElement.classList.add("dark")}})();
