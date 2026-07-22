var serverPort = typeof UI_SERVER_PORT !== 'undefined' ? UI_SERVER_PORT : '3100';
var wdaPort = typeof WDA_PORT !== 'undefined' ? WDA_PORT : '8432';
var step = typeof STEP !== 'undefined' ? STEP : 'find_login';

function ocrFind(text) {
    var url = 'http://localhost:' + serverPort + '/ocr?wdaPort=' + wdaPort + '&text=' + encodeURIComponent(text);
    var resp = http.get(url);
    return json(resp.body);
}

function wdaTap(x, y) {
    var url = 'http://localhost:' + wdaPort + '/wda/tap/0';
    var body = JSON.stringify({x: x, y: y});
    http.post(url, {headers: {'Content-Type': 'application/json'}, body: body});
}

function ocrTap(text) {
    var result = ocrFind(text);
    if (result.found && result.center_x && result.center_y) {
        wdaTap(result.center_x, result.center_y);
        return result;
    }
    return result;
}

try {
    if (step === 'find_login') {
        var result = ocrFind('登录');
        if (!result.found) result = ocrFind('Sign In');
        if (!result.found) result = ocrFind('Continue');
        output.found = result.found || false;
        output.text = result.text || '';
        if (result.found && result.center_x && result.center_y) {
            wdaTap(result.center_x, result.center_y);
            output.tapped = true;
        } else {
            output.tapped = false;
        }

    } else if (step === 'find_password') {
        var result = ocrFind('通过密码登录');
        if (!result.found) result = ocrFind('Use Password');
        if (!result.found) result = ocrFind('密码登录');
        output.found = result.found || false;
        output.text = result.text || '';
        if (result.found && result.center_x && result.center_y) {
            wdaTap(result.center_x, result.center_y);
            output.tapped = true;
        } else {
            output.tapped = false;
        }

    } else if (step === 'find_passcode_key') {
        var targetDigit = typeof DIGIT !== 'undefined' ? DIGIT : '0';
        var result = ocrFind(targetDigit);
        output.found = result.found || false;
        output.text = result.text || '';
        output.x = result.center_x || 0;
        output.y = result.center_y || 0;
        if (result.found && result.center_x && result.center_y) {
            var tapCount = typeof TAP_COUNT !== 'undefined' ? parseInt(TAP_COUNT) : 1;
            for (var i = 0; i < tapCount; i++) {
                wdaTap(result.center_x, result.center_y);
            }
            output.tapped = true;
        } else {
            output.tapped = false;
        }

    } else if (step === 'find_faceid') {
        var result = ocrFind('面容 ID');
        if (!result.found) result = ocrFind('面容ID');
        if (!result.found) result = ocrFind('Face ID');
        output.found = result.found || false;
        output.text = result.text || '';
        if (result.found && result.center_x && result.center_y) {
            wdaTap(result.center_x, result.center_y);
            output.tapped = true;
        } else {
            output.tapped = false;
        }
    }
} catch (e) {
    output.ocrError = String(e);
    output.found = false;
    output.tapped = false;
}
