; ---- 1000C85E ----
?_1378:
    mov eax, 145
    ret
?_1379:
    dd ?_1336
    dd ?_1337
    dd ?_1378
    dd ?_1378
    dd ?_1378
    dd ?_1338
    dd ?_1378
    dd ?_1339
    dd ?_1340
    dd ?_1341
    dd ?_1356
    dd ?_1378
    dd ?_1342
    dd ?_1378
    dd ?_1343
    dd ?_1344
    dd ?_1336
    dd ?_1345
    dd ?_1346
    dd ?_1347
    dd ?_1347
    dd ?_1350
    dd ?_1351
    dd ?_1336
    dd ?_1352
    dd ?_1338
    dd ?_1353
    dd ?_1344
    dd ?_1378
    dd ?_1354
    dd ?_1356
    dd ?_1355
    dd ?_1356
    dd ?_1356
    dd ?_1336
    dd ?_1356
    dd ?_1356
    dd ?_1338
    dd ?_1356
    dd ?_1356
    dd ?_1336
    dd ?_1342
    dd ?_1357
    dd ?_1358
    dd ?_1359
    dd ?_1359
    dd ?_1338
    dd ?_1362
    dd ?_1356
    dd ?_1336
    dd ?_1360
    dd ?_1336
    dd ?_1361
    dd ?_1336
    dd ?_1356
    dd ?_1356
    dd ?_1338
    dd ?_1358
    dd ?_1343
    dd ?_1362
    dd ?_1378
    dd ?_1363
    dd ?_1364
    dd ?_1338
    dd ?_1338
    dd ?_1365
    dd ?_1357
    dd ?_1366
    dd ?_1336
    dd ?_1367
    dd ?_1368
    dd ?_1338
    dd ?_1369
    dd ?_1370
    dd ?_1338
    dd ?_1371
    dd ?_1362
    dd ?_1372
    dd ?_1372
    dd ?_1336
    dd ?_1351
    dd ?_1336
    dd ?_1373
    dd ?_1374
    dd ?_1338
    dd ?_1338
    dd ?_1378
    dd ?_1356
    dd ?_1336
    dd ?_1375
    dd ?_1336
    dd ?_1362
    dd ?_1377
    dd ?_1363
    dd ?_1376
    dd ?_1376
    dd ?_1362
    dd ?_1352
    dd ?_1378
    dd ?_1356
    dd ?_1369
    dd ?_1356
    dd ?_1338
?_1380: push ebx
    push esi
    push edi
    mov edi, dword [esp+10H]
    mov ebx, 1
    mov esi, dword [edi+95H]
?_1381: mov al, byte [esi]
    cmp al, 6
    jz ?_1386
    and eax, 0FFH
    push esi
    call near [?_5259+eax*4]
    add esp, 4
    test eax, eax
    jz ?_1382
    xor ebx, ebx
?_1382: mov esi, dword [esi+95H]
    test ebx, ebx
    jnz ?_1381
?_1383: mov cl, byte [edi]
    mov eax, edi
    cmp cl, 6
    jz ?_1385
?_1384: mov byte [eax], 2
    mov eax, dword [eax+95H]
    cmp byte [eax], 6
    jnz ?_1384
?_1385: pop edi
    mov byte [eax], 2
    pop esi
    mov eax, 1
    pop ebx
    ret
