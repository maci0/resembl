; ---- 1000CBD0 ----
?_1400:
    sub esp, 12
    push esi
    mov esi, dword [esp+14H]
    mov eax, dword [esi+14H]
    cmp eax, -1
    je ?_1406
    push eax
    push esi
    call ?_1389
    mov dword [esi+14H], eax
    push eax
    lea eax, [esp+10H]
    lea ecx, [esp+20H]
    push eax
    lea edx, [esp+18H]
    push ecx
    push edx
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1401
    push 8
    push ?_5269
    push 9067
    jmp ?_1416
?_1401: mov eax, dword [esp+8H]
    test eax, eax
    jz ?_1402
    add eax, 93
    jmp ?_1404
?_1402: mov eax, dword [esp+14H]
    test eax, eax
    jz ?_1403
    add eax, 20
    jmp ?_1404
?_1403: mov eax, dword [esp+4H]
    add eax, 376
?_1404: mov edx, dword [eax]
    xor ecx, ecx
    mov cx, word [esi+18H]
    push ecx
    push 0
    push 1
    push edx
    call ?_2482
    add esp, 16
    test eax, eax
    jnz ?_1405
    push 8
    push ?_5268
    push 9091
    jmp ?_1416
?_1405: mov eax, dword [eax+0EH]
    mov ecx, dword [esi+1FH]
    cmp eax, ecx
    jge ?_1406
    push 8
    push ?_5267
    push 9103
    jmp ?_1416
?_1406: mov eax, dword [esi+10H]
    cmp eax, -1
    je ?_1417
    push eax
    push esi
    call ?_1389
    lea ecx, [esp+0CH]
    mov dword [esi+10H], eax
    push eax
    lea edx, [esp+20H]
    push ecx
    lea eax, [esp+1CH]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1407
    push 8
    push ?_5266
    push 9131
    jmp ?_1416
?_1407: mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_1409
    mov ax, word [eax+27H]
    cmp ax, 65535
    jz ?_1408
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea ecx, [eax+eax*8]
    lea eax, [?_5632+ecx*4]
    jmp ?_1415
?_1408: xor eax, eax
    jmp ?_1415
?_1409: mov eax, dword [esp+14H]
    test eax, eax
    jz ?_1413
    mov cx, word [eax]
    cmp cx, 42
    jz ?_1410
    cmp cx, 278
    jz ?_1410
    cmp cx, 477
    jnz ?_1412
?_1410: mov edx, dword [esi+1FH]
    xor ecx, ecx
    mov cx, word [esi+18H]
    push edx
    push ecx
    push eax
    call ?_2983
    mov ecx, dword [esi+1FH]
    add esp, 12
    cmp eax, ecx
    jge ?_1411
    push 8
    push ?_5265
    push 9165
    jmp ?_1416
?_1411: mov eax, dword [esp+14H]
?_1412: push eax
    call ?_2957
    add esp, 4
    jmp ?_1415
?_1413: mov edx, dword [esi+1FH]
    mov ecx, dword [esp+4H]
    xor eax, eax
    push edx
    mov ax, word [esi+18H]
    push eax
    push ecx
    call ?_3002
    mov ecx, dword [esi+1FH]
    add esp, 12
    cmp eax, ecx
    jge ?_1414
    push 8
    push ?_5264
    push 9187
    jmp ?_1416
?_1414: mov eax, dword [esp+4H]
?_1415: mov ecx, dword [esi+23H]
    test ecx, ecx
    jz ?_1417
    test eax, eax
    jz ?_1417
    mov dl, byte [esi+1EH]
    mov eax, dword [eax+178H]
    push edx
    push eax
    call ?_2929
    mov ecx, dword [esi+1FH]
    add esp, 8
    imul ecx, dword [esi+23H]
    cmp eax, ecx
    jge ?_1417
    push 8
    push ?_5263
    push 9215
?_1416: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    add esp, 12
    ret
