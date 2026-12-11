; ---- 1001A060 ----
?_3016:
    push 30
    push 0
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jz ?_3021
    push esi
    mov esi, 2
?_3017: mov eax, dword [eax+5DH]
    push 255
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_3020
    mov ecx, dword [eax+14H]
    push 5
    push 1
    push ecx
    call ?_2482
    add esp, 12
    test eax, eax
    jz ?_3020
?_3018: cmp dword [eax+0EH], esi
    jz ?_3019
    mov dword [eax+0EH], esi
?_3019: call ?_2461
    test eax, eax
    jnz ?_3018
?_3020: call ?_2587
    test eax, eax
    jnz ?_3017
    pop esi
?_3021: ret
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
    nop
    nop
    nop
