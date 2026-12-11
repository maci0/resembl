; ---- 1000F590 ----
?_1745:
    mov eax, dword [esp+4H]
    mov ecx, dword [?_5380]
    push esi
    push edi
    mov edx, dword [eax+10H]
    mov dword [eax+14H], ecx
    push edx
    push 1
    push 1
    call ?_2609
    mov esi, eax
    add esp, 12
    test esi, esi
    jnz ?_1746
    push 1
    push ?_5325
    push 19092
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    ret
