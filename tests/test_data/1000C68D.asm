; ---- 1000C68D ----
?_1328:
    lea eax, [ecx+ecx*2]
    shl eax, 3
    sub eax, ecx
    lea eax, [?_5254+eax*4]
    ret
    nop
    nop
    nop
?_1329: mov eax, dword [esp+4H]
    push esi
    push 5
    push 1
    mov ecx, dword [eax+178H]
    push ecx
    call ?_2482
    mov esi, eax
    add esp, 12
    test esi, esi
    jz ?_1333
?_1330: xor edx, edx
    mov dx, word [esi]
    push edx
    call ?_1326
    add esp, 4
    test eax, eax
    jnz ?_1331
    call ?_2461
    mov esi, eax
    test esi, esi
    jnz ?_1330
    push eax
    call ?_1326
    add esp, 4
    pop esi
    ret
?_1331: mov ecx, dword [eax+58H]
    cmp ecx, 1
    jz ?_1332
    cmp ecx, 2
    jnz ?_1334
?_1332: mov ecx, dword [esi+20H]
    test ecx, ecx
    jg ?_1334
?_1333: push 0
    call ?_1326
    add esp, 4
?_1334: pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
