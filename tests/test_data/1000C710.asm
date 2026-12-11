; ---- 1000C710 ----
?_1335:
    mov eax, dword [esp+4H]
    mov dl, byte [eax]
    mov ecx, edx
    and ecx, 0FFH
    add ecx, -3
    cmp ecx, 102
    ja ?_1378
    jmp near [?_1379+ecx*4]
?_1336: mov eax, 28
    ret
?_1337: mov eax, 17
    ret
?_1338: mov eax, 20
    ret
?_1339: mov eax, 80
    ret
?_1340: mov eax, 42
    ret
?_1341: mov eax, 73
    ret
?_1342: mov eax, 33
    ret
?_1343: mov eax, 39
    ret
?_1344: mov eax, 30
    ret
?_1345: mov eax, 22
    ret
?_1346: mov eax, 57
    ret
?_1347: xor ecx, ecx
    push esi
    mov cl, byte [eax+14H]
    push edi
    mov edi, ecx
    cmp dl, 22
    test edi, edi
    lea edx, [eax+15H]
    mov esi, 21
    jle ?_1349
?_1348: xor ecx, ecx
    xor eax, eax
    mov cl, byte [edx+1H]
    mov al, byte [edx]
    imul ecx, eax
    add ecx, 4
    add esi, ecx
    add edx, ecx
    dec edi
    jnz ?_1348
?_1349: mov eax, esi
    pop edi
    pop esi
    ret
?_1350: xor ecx, ecx
    mov cl, byte [eax+14H]
    mov eax, ecx
    lea eax, [eax+eax*4+15H]
    ret
?_1351: mov eax, 36
    ret
?_1352: mov eax, 40
    ret
?_1353: mov eax, 95
    ret
?_1354: mov al, byte [eax+10H]
    sub al, 14
    neg al
    sbb eax, eax
    and eax, 7CH
    add eax, 17
    ret
?_1355: mov eax, 61
    ret
?_1356: mov eax, 24
    ret
?_1357: mov eax, 31
    ret
?_1358: mov eax, 32
    ret
?_1359: mov eax, 60
    ret
?_1360: mov eax, 93
    ret
?_1361: mov eax, 69
    ret
?_1362: mov eax, 52
    ret
?_1363: mov eax, 47
    ret
?_1364: mov eax, 74
    ret
?_1365: mov eax, 23
    ret
?_1366: mov eax, 25
    ret
?_1367: mov eax, 21
    ret
?_1368: mov eax, 54
    ret
?_1369: mov eax, 144
    ret
?_1370: mov eax, 53
    ret
?_1371: mov eax, 64
    ret
?_1372: mov eax, 68
    ret
?_1373: mov eax, 97
    ret
?_1374: mov eax, 56
    ret
?_1375: mov eax, 26
    ret
?_1376: mov eax, 41
    ret
?_1377: mov eax, 128
    ret
