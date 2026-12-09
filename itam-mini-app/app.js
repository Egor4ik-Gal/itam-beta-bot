"use strict";

const icons = {
  home: '<path d="m3 10 9-7 9 7M5 9v11h14V9M10 20v-6h4v6"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
  user: '<circle cx="12" cy="7" r="4"/><path d="M4.5 21v-2a7.5 7.5 0 0 1 15 0v2"/>',
  users: '<circle cx="9" cy="7" r="4"/><path d="M2 21v-2a7 7 0 0 1 14 0v2M16 3.2a4 4 0 0 1 0 7.6m2 3a6 6 0 0 1 4 5.7V21"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  qr: '<rect x="3" y="3" width="6" height="6" rx="1"/><rect x="3" y="15" width="6" height="6" rx="1"/><rect x="15" y="3" width="6" height="6" rx="1"/><path d="M15 13v8h4m2-8v3h-3m3 5h.01"/>',
  chevron: '<path d="m9 5 7 7-7 7"/>',
  lock: '<rect x="4" y="10" width="16" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
  book: '<path d="M12 5c-3-2-6-2-9-1v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1v15"/>',
  trophy: '<path d="M8 4h8v5a4 4 0 0 1-8 0V4Zm0 2H4v2a4 4 0 0 0 4 4m8-6h4v2a4 4 0 0 1-4 4m-4 1v6m-4 1h8"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  send: '<path d="m3 10 18-7-7 18-3-8-8-3Zm8 3 10-10"/>'
};

function icon(name) {
  return '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icons[name] + '</svg>';
}

const navigation = [
  ["today", "Сегодня", "home"],
  ["events", "Афиша", "calendar"],
  ["opportunities", "Возможности", "compass"],
  ["profile", "Профиль", "user"]
];
const subnavigation = [
  ["opportunities", "Витрина", "compass"],
  ["mentors", "Менторы", "users"],
  ["people", "Люди", "search"]
];

const opportunities = [
  { title: "Алгоритмы и структуры данных", type: "Курсы", note: "Уведомления о предстоящих занятиях" },
  { title: "Backend-разработка", type: "Курсы", note: "Уведомления о предстоящих занятиях" },
  { title: "Клуб разработчиков", type: "Клубы", note: "Встречи и совместные проекты" },
  { title: "Проекты ITAM", type: "Возможности", note: "Практика в студенческой команде" }
];
const mentors = [
  { title: "Алгоритмы и собеседования", type: "Алгоритмы", note: "Подготовка к собеседованиям и олимпиадам" },
  { title: "Базы данных", type: "БД", note: "SQL и проектирование баз данных" },
  { title: "Разработка с ИИ", type: "ИИ-разработка", note: "Модели и ИИ-агенты" },
  { title: "Информационная безопасность", type: "Кибербезопасность", note: "Первые шаги в профессии" }
];
const people = [
  { title: "Алекс", note: "МИСИС · Python, алгоритмы" },
  { title: "Саша", note: "ITAM · дизайн, разработка" },
  { title: "Женя", note: "ITAM.Courses · машинное обучение" }
];

const screen = document.querySelector("#screen");
const nav = document.querySelector("#navigation");
const subnav = document.querySelector("#subnavigation");
const checkIn = document.querySelector("#check-in");
const dialog = document.querySelector("#dialog");
const dialogTitle = document.querySelector("#dialog-title");
const dialogContent = document.querySelector("#dialog-content");
const pageNames = new Set([...navigation, ...subnavigation].map(([name]) => name));
let publicProfile = readProfileSetting();
let page = "today";
let category = "Все";

function readProfileSetting() {
  try {
    return localStorage.getItem("itam.demo.public-profile") === "true";
  } catch {
    return false;
  }
}

function links(items, active, className = "") {
  return items.map(([route, label, symbol]) =>
    '<a class="' + className + '" href="#' + route + '"' + (route === active ? ' aria-current="page"' : "") + '>' + icon(symbol) + "<span>" + label + "</span></a>"
  ).join("");
}

function intro(label, title, description) {
  return '<section class="intro"><p class="eyebrow">' + label + "</p><h1>" + title + '</h1><p class="description">' + description + "</p></section>";
}

function search(placeholder) {
  return '<label class="search">' + icon("search") + '<span class="sr-only">' + placeholder + '</span><input id="query" type="search" placeholder="' + placeholder + '" autocomplete="off"></label>';
}

function filters(names) {
  return '<div class="filters" aria-label="Фильтры">' + names.map(name =>
    '<button type="button" class="chip" data-filter="' + name + '" aria-pressed="' + (name === "Все") + '">' + name + "</button>"
  ).join("") + "</div>";
}

function action(title, note = "", symbol = "", className = "") {
  return '<button type="button" class="action card ' + className + '" data-stub="' + title + '">' +
    (symbol ? icon(symbol) : "") + "<span><strong>" + title + "</strong>" +
    (note ? "<small>" + note + "</small>" : "") + "</span>" + icon("chevron") + "</button>";
}

function todayScreen() {
  return "<h1>Моё расписание</h1>";
}

function eventsScreen() {
  return "<h1>Афиша ITAM</h1>";
}

function opportunitiesScreen() {
  return intro("Возможности ITAM", "Найдите своё в IT", "Клубы, курсы, проекты и люди, с которых можно начать") +
    search("Клуб, курс или справка") + filters(["Все", "Клубы", "Курсы", "Возможности"]) +
    '<div id="results"></div>';
}

function mentorsScreen() {
  return intro("ITAM Alumni", "Найдите своего ментора", "Выпускники помогают с карьерой, технологиями и выбором профессионального трека") +
    '<button type="button" class="action card callout" data-stub="Подбор ментора"><span><small>Не знаете, кого выбрать?</small><strong>Опишите запрос — мы подберём</strong></span>' + icon("chevron") + "</button>" +
    search("Имя или направление") + filters(["Все", "Алгоритмы", "БД", "ИИ-разработка", "Кибербезопасность"]) +
    '<p class="results-count" id="result-count" aria-live="polite"></p><div id="results"></div>';
}

function peopleScreen() {
  return intro("Сообщество ITAM", "Найдите своих", "Ищите одногруппников, участников клубов и людей с похожими интересами") +
    search("Имя, группа, клуб или интерес") +
    '<p class="privacy-note">' + icon("lock") + "Здесь видны только участники, которые сами открыли профиль</p>" +
    action("Подобрать по запросу", "Кого ищут и с чем готовы помочь", "search", "match") +
    '<h2 class="block-heading">Участники</h2><p class="section-note" id="result-count" aria-live="polite"></p><div id="results"></div>';
}

function profileScreen() {
  return '<div class="profile-header"><div class="avatar" aria-hidden="true">Д</div><div><p class="eyebrow">Профиль участника</p><h1>Демо-профиль</h1></div></div>' +
    '<section class="feature card"><div class="feature-top"><span class="tile-icon">' + icon("trophy") + '</span><div><h2>Перезачёт предметов</h2><p>Загрузите результат соревнования и подтверждающие материалы.</p></div></div>' +
    '<div class="buttons"><button type="button" class="primary" data-stub="Подать достижение">' + icon("plus") + 'Подать достижение</button><button type="button" class="secondary" data-stub="Мои заявки">Мои заявки</button></div></section>' +
    '<div class="list">' + action("Посещения мероприятий", "Мероприятия, на которых вы отметились", "calendar") +
    action("Посещения курсов", "Курсы и даты посещённых занятий", "book") +
    '<label class="profile-option card"><span class="tile-icon">' + icon("users") + '</span><span><strong>Публичный профиль</strong><small>Показывать профиль в поиске участников и на страницах клубов.</small></span><input class="switch" type="checkbox" role="switch" aria-label="Публичный профиль" id="public-profile"' + (publicProfile ? " checked" : "") + '></label>' +
    action("Анкета профиля", "Имя, группа, интересы и плашки для знакомств") + action("Оспорить посещение или баллы") + "</div>" +
    '<section class="feature card feedback"><div class="feature-top"><span class="tile-icon">' + icon("send") + '</span><div><h2>Помоги сделать бот лучше</h2><p>Сообщения об ошибках и идеи помогают быстрее исправлять проблемы и улучшать бот.</p></div></div>' +
    '<form id="feedback"><div class="feedback-types"><button type="button" class="chip" data-feedback="idea" aria-pressed="true">Поделиться идеей</button><button type="button" class="chip" data-feedback="bug" aria-pressed="false">Сообщить об ошибке</button></div>' +
    '<label id="feedback-label" for="message">Что можно улучшить?</label><textarea id="message" maxlength="4000" placeholder="Расскажи об идее или впечатлении от бота"></textarea><output class="counter" for="message" id="counter">0 / 4000</output><button class="primary" type="submit" disabled>Отправить</button></form></section>';
}

const screens = {
  today: todayScreen,
  events: eventsScreen,
  opportunities: opportunitiesScreen,
  mentors: mentorsScreen,
  people: peopleScreen,
  profile: profileScreen
};

function renderPage(moveFocus = false) {
  const requested = location.hash.slice(1);
  page = pageNames.has(requested) ? requested : "today";
  const hasSubnav = subnavigation.some(([route]) => route === page);

  category = "Все";
  nav.innerHTML = links(navigation, hasSubnav ? "opportunities" : page, "nav-link");
  subnav.innerHTML = hasSubnav ?
    '<div class="subnav-shell"><nav class="subnav" aria-label="Возможности">' + links(subnavigation, page) + "</nav></div>" : "";
  checkIn.hidden = page === "today" || page === "events";
  screen.innerHTML = screens[page]();
  renderResults();
  if (moveFocus) {
    window.scrollTo(0, 0);
    screen.focus({ preventScroll: true });
  }
}

function matches(query, ...fields) {
  return fields.some(field => field.toLocaleLowerCase("ru").includes(query));
}

function countLabel(number, forms) {
  const tens = number % 100;
  const ones = number % 10;
  if (tens >= 11 && tens <= 14) return number + " " + forms[2];
  if (ones === 1) return number + " " + forms[0];
  if (ones >= 2 && ones <= 4) return number + " " + forms[1];
  return number + " " + forms[2];
}

function renderResults() {
  const results = screen.querySelector("#results");
  if (!results) return;

  const query = screen.querySelector("#query").value.trim().toLocaleLowerCase("ru");
  const count = screen.querySelector("#result-count");
  const empty = '<p class="card placeholder">Ничего не найдено</p>';

  const catalog = { opportunities, mentors, people };
  const items = catalog[page].filter(item =>
    (category === "Все" || category === item.type) && matches(query, item.title, item.note, item.type || "")
  );

  if (page === "opportunities") {
    const courses = items.filter(item => item.type === "Курсы");
    const other = items.filter(item => item.type !== "Курсы");
    const courseCards = courses.map(course =>
      '<button type="button" class="course" data-stub="' + course.title + '"><span class="course-tag">' + icon("book") +
      ' Регулярный курс</span><h3>' + course.title + '</h3><p class="section-note">' + course.note + "</p></button>"
    ).join("");
    results.innerHTML = items.length ?
      (courses.length ? '<h2 class="block-heading">Регулярные курсы</h2><p class="section-note">Запишитесь на курс — бот напомнит о занятиях и переносах</p><div class="course-list">' + courseCards + "</div>" : "") +
      (other.length ? '<h2 class="block-heading">Клубы и проекты</h2><div class="list">' + other.map(item => action(item.title, item.note)).join("") + "</div>" : "") : empty;
    return;
  }

  count.textContent = page === "people" ?
    countLabel(items.length, ["демо-профиль", "демо-профиля", "демо-профилей"]) :
    countLabel(items.length, ["направление", "направления", "направлений"]);
  results.innerHTML = items.length ? '<div class="list">' + items.map(item => action(item.title, item.note)).join("") + "</div>" : empty;
}

function openDialog(title, message) {
  dialogTitle.textContent = title;
  dialogContent.textContent = message;
  if (!dialog.open) dialog.showModal();
}

screen.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;

  if (button.dataset.filter) {
    category = button.dataset.filter;
    for (const chip of screen.querySelectorAll("[data-filter]")) {
      chip.setAttribute("aria-pressed", chip === button);
    }
    renderResults();
  } else if (button.dataset.stub) {
    openDialog(button.dataset.stub, "Это демонстрационная кнопка.");
  } else if (button.dataset.feedback) {
    const isBug = button.dataset.feedback === "bug";
    screen.querySelector("#feedback-label").textContent = isBug ? "Что случилось?" : "Что можно улучшить?";
    screen.querySelector("#message").placeholder = isBug ? "Опиши ошибку и как она возникла" : "Расскажи об идее или впечатлении от бота";
    for (const option of screen.querySelectorAll("[data-feedback]")) {
      option.setAttribute("aria-pressed", option === button);
    }
  }
});

screen.addEventListener("input", event => {
  if (event.target.id === "query") renderResults();
  if (event.target.id === "message") {
    const message = event.target.value;
    screen.querySelector("#counter").value = message.length + " / 4000";
    screen.querySelector("#feedback [type=submit]").disabled = !message.trim();
  }
});

screen.addEventListener("change", event => {
  if (event.target.id !== "public-profile") return;

  publicProfile = event.target.checked;
  try {
    localStorage.setItem("itam.demo.public-profile", String(publicProfile));
  } catch {
    // Keep the choice for the current visit if browser storage is disabled.
  }
});

screen.addEventListener("submit", event => {
  if (event.target.id !== "feedback") return;

  event.preventDefault();
  openDialog("Обратная связь", "Отправка недоступна в демоверсии. Введённый текст остался в форме.");
});

checkIn.innerHTML = icon("qr");
checkIn.addEventListener("click", () => {
  openDialog("Отметить посещение", "Для отметки посещения нужен QR-сканер в мобильном Telegram. В локальной версии это демонстрационная кнопка.");
});

window.addEventListener("hashchange", () => renderPage(true));
renderPage();
