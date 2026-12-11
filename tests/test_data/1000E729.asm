; ---- 1000E729 ----
?_1607:
    mov edx, dword [esp+8H]
    xor ecx, ecx
    mov cx, word [esi+14H]
    add edx, 20
    push ecx
    push edx
    call ?_2502
    mov eax, dword [esp+14H]
    add esp, 8
    test eax, eax
    jz ?_1608
    mov byte [eax], 1
?_1608: xor eax, eax
    pop esi
    ret
    nop
