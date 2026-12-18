const q=new URLSearchParams(location.search);location.replace('/missions?step=receive'+(q.get('mission')?'&filming='+encodeURIComponent(q.get('mission')):''));
