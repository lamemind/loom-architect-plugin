/** The layout problems of the open page, as texts. Playwright sends the source of this function to the browser, so the
 * function cannot use anything from outside its body. */
export function findLayoutProblems() {
  const roundingMargin = 1;
  const shortText = (element) => element.textContent.trim().replace(/\s+/g, ' ').slice(0, 40);

  const isOverflowing = (element) => {
    const { display, overflowX } = getComputedStyle(element);
    return element.clientWidth > 0 && element.scrollWidth > element.clientWidth + roundingMargin
      && overflowX === 'visible' && display !== 'inline';
  };
  const overflowingElements = [...document.querySelectorAll('body *')].filter(isOverflowing);
  // the content that leaves a block also leaves the ones around it: only the innermost one is the cause
  const innermostElements = overflowingElements.filter((element) =>
    !overflowingElements.some((otherElement) => otherElement !== element && element.contains(otherElement)));

  const holdsText = (box, textBox) => textBox.left >= box.left - roundingMargin && textBox.right <= box.right + roundingMargin
    && textBox.top >= box.top - textBox.height / 4 && textBox.bottom <= box.bottom + textBox.height / 4;
  const touchesText = (box, textBox) => textBox.left < box.right && textBox.right > box.left
    && textBox.top < box.bottom && textBox.bottom > box.top;
  const leavesItsBox = (textElement) => {
    const textBox = textElement.getBoundingClientRect();
    const boxGroup = textElement.closest('g:has(> rect)');
    if (!boxGroup || !textBox.width) return false;
    // a rect that the text does not touch is a sign beside it, like the colour of a legend
    const touchedBoxes = [...boxGroup.querySelectorAll(':scope > rect')].map((frame) => frame.getBoundingClientRect())
      .filter((box) => touchesText(box, textBox));
    return touchedBoxes.length > 0 && !touchedBoxes.some((box) => holdsText(box, textBox));
  };

  return [
    ...(document.documentElement.scrollWidth > innerWidth + roundingMargin ? ['the page is wider than the window'] : []),
    ...innermostElements.map((element) => `wider than its place: <${element.tagName.toLowerCase()}> ${shortText(element)}`),
    ...[...document.querySelectorAll('svg text')].filter(leavesItsBox)
      .map((textElement) => `text out of its box: ${shortText(textElement)}`),
  ];
}
