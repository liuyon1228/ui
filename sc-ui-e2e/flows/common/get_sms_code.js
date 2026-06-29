var phone = typeof SMS_PHONE !== 'undefined' ? SMS_PHONE : '';

output.code = '';
output.success = false;

if (!phone) {
    output.error = 'SMS_PHONE is not set';
} else {
    try {
        var url = 'https://fproject.immomo.com/inner/admin/why/getSmsVerifyCode?phone=' + encodeURIComponent(phone);
        var resp = http.get(url);
        var data = json(resp.body);
        if (data.ec === 0 && data.data && data.data.code) {
            output.code = data.data.code;
            output.success = true;
        } else {
            output.error = 'API returned ec=' + data.ec + ' em=' + (data.em || '');
        }
    } catch (e) {
        output.error = String(e);
    }
}
