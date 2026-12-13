// Заголовки и таблицы относятся к периоду, уже применённому на сервере.
const printButton = document.getElementById('print');
const periodForm = printButton.form;
function syncPeriod() {
    const changed = [...periodForm.querySelectorAll('input[type=date]')]
        .some(input => input.value !== input.defaultValue);
    printButton.disabled = changed;
    printButton.textContent = changed ? 'Сначала нажмите «Показать»' : 'Печать';
    periodForm.closest('main').classList.toggle('period-changed', changed);
}
printButton.onclick = () => window.print();
periodForm.addEventListener('input', syncPeriod);
periodForm.addEventListener('change', syncPeriod);
window.addEventListener('pageshow', syncPeriod);
window.addEventListener('beforeprint', syncPeriod);
syncPeriod();
