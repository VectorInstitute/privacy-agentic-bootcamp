/**
 * Behaviour every embedded figure shares, whichever runtime drew it.
 */

/**
 * Tell an embedding page how tall this component actually is.
 *
 * A component in an iframe with a guessed height gets its own scrollbar, and the
 * reader has to scroll inside the figure to reach its controls while the article
 * scrolls underneath them. That is the single worst thing about an embedded
 * figure and it is entirely avoidable: the component knows its own height, so it
 * says so, on load and whenever it reflows.
 *
 * Posted to `*` deliberately. The receiving page is whatever CMS ends up hosting
 * this, we do not know its origin, and the message carries no data worth
 * protecting. A host that does not listen is unaffected.
 */
export function publishHeight() {
  if (typeof window === "undefined" || window.parent === window) return;
  let last = 0;
  const send = () => {
    // The body, not the document: documentElement.scrollHeight is floored at
    // the iframe's viewport, so an embed that starts taller than its content
    // could grow but never shrink back.
    const style = getComputedStyle(document.body);
    const height = Math.ceil(
      document.body.scrollHeight +
        (parseFloat(style.marginTop) || 0) + (parseFloat(style.marginBottom) || 0)
    );
    if (height === last) return;
    last = height;
    window.parent.postMessage({ type: "artifact:height", height }, "*");
  };
  send();
  if (window.ResizeObserver) new ResizeObserver(send).observe(document.body);
  window.addEventListener("load", send);
}
