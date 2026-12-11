; ---- 10015CB0 ----
?_2404:
    push esi
    push edi
    xor esi, esi
?_2405: mov eax, dword [?_5690]
    add eax, esi
    cmp byte [eax], 0
    jz ?_2406
    push eax
    call ?_2627
    add esp, 4
?_2406: add esi, 169
    cmp esi, 43264
    jl ?_2405
    mov edi, dword [?_5690]
    mov ecx, 10816
    xor eax, eax
    rep stosd
    pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
