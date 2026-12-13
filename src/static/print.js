// Печатать можно только сводку за уже применённый период.
const printButton = document.getElementById('print');
printButton.onclick = () => window.print();
printButton.form.addEventListener('input', () => {
    const changed = [...printButton.form.querySelectorAll('input[type=date]')]
        .some(input => input.value !== input.defaultValue);
    printButton.disabled = changed;
    printButton.textContent = changed ? 'Сначала нажмите «Показать»' : 'Печать';
});
