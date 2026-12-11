; ---- 10016FAB ----
?_2589:
    mov al, byte [?_5537]
    test al, al
    jz ?_2591
    mov eax, dword [?_5545]
    mov byte [?_5537], 0
    cmp eax, esi
    jnc ?_2594
?_2590: cmp byte [eax], 0
    jnz ?_2593
    add eax, 169
    cmp eax, esi
    mov dword [?_5545], eax
    jc ?_2590
    jmp ?_2593
?_2591: mov eax, dword [?_5545]
?_2592: add eax, 169
    cmp eax, esi
    mov dword [?_5545], eax
    jnc ?_2594
    cmp byte [eax], 0
    jz ?_2592
?_2593: cmp eax, esi
    jc ?_2595
?_2594: xor eax, eax
    pop esi
    ret
