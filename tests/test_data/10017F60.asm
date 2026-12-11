; ---- 10017F60 ----
?_2753:
    push esi
    mov esi, dword [esp+8H]
    push esi
    call ?_2963
    add esp, 4
    test eax, eax
    jz ?_2754
    mov ecx, dword [esi+2H]
    add eax, 93
    push ecx
    push eax
    call ?_2512
    add esp, 8
?_2754: pop esi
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
    nop
    nop
?_2755: mov eax, dword [esp+4H]
    test eax, eax
    jz ?_2756
    cmp word [eax], -1
    jz ?_2756
    push eax
    call ?_1237
    pop ecx
?_2756: ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
