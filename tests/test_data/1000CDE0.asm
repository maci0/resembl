; ---- 1000CDE0 ----
?_1418:
    sub esp, 16
    push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+24H]
    mov eax, dword [edi+10H]
    push eax
    push edi
    call ?_1389
    lea ecx, [esp+18H]
    mov dword [edi+10H], eax
    push eax
    lea edx, [esp+28H]
    push ecx
    lea eax, [esp+28H]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1419
    push 1
    push ?_5273
    push 9277
    jmp ?_1431
?_1419: mov eax, dword [esp+18H]
    mov edx, dword [esp+10H]
    test eax, eax
    jz ?_1420
    mov ebp, eax
    jmp ?_1421
?_1420: mov eax, dword [esp+1CH]
    test eax, eax
    mov ebp, eax
    jnz ?_1421
    mov ebp, edx
?_1421: mov al, byte [edi+14H]
    lea esi, [edi+15H]
    test al, al
    mov dword [esp+14H], 0
    jbe ?_1427
?_1422: movsx ebx, byte [esi]
    movsx edi, byte [esi+1H]
    inc esi
    xor eax, eax
    inc esi
    mov ax, word [esi]
    add esi, 2
    add eax, ebp
    test edx, edx
    jz ?_1423
    lea ecx, [edx+4H]
    cmp eax, ecx
    jz ?_1428
    lea ecx, [edx+5CH]
    cmp eax, ecx
    jnz ?_1423
    mov eax, dword [esi]
    mov edx, dword [ecx]
    add eax, edx
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jz ?_1429
    mov eax, dword [eax+5CH]
    mov edx, dword [esp+10H]
    cmp eax, -1
    jz ?_1423
    cmp eax, dword [edx+4H]
    jnz ?_1430
?_1423: mov eax, ebx
    dec eax
    jz ?_1425
    dec eax
    jz ?_1424
    sub eax, 2
    jnz ?_1426
    test edi, edi
    jbe ?_1426
    lea esi, [esi+edi*4]
    jmp ?_1426
?_1424: test edi, edi
    jbe ?_1426
    lea esi, [esi+edi*2]
    jmp ?_1426
?_1425: test edi, edi
    jbe ?_1426
    add esi, edi
?_1426: mov edi, dword [esp+24H]
    mov eax, dword [esp+14H]
    xor ecx, ecx
    inc eax
    mov cl, byte [edi+14H]
    mov dword [esp+14H], eax
    cmp eax, ecx
    jc ?_1422
?_1427: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 16
    ret
?_1428: push 1
    push ?_5272
    push 9337
    jmp ?_1431
?_1429: push 1
    push ?_5271
    push 9371
    jmp ?_1431
?_1430: push 1
    push ?_5270
    push 9381
?_1431: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
    nop
    nop
    nop
    nop
    nop
