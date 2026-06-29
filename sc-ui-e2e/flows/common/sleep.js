var ms = Number(SLEEP_MS) || 5000;
var start = new Date().getTime();
while (new Date().getTime() - start < ms) {}
