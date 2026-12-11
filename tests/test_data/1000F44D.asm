; ---- 1000F44D ----
?_1735:
    xor ecx, ecx
    xor edx, edx
    mov cx, word [edi]
    mov dx, word [eax]
    push ecx
    push edx
    push ebp
    call ?_2713
    mov eax, dword [esp+20H]
    add esp, 12
    test eax, eax
    jz ?_1736
    mov byte [eax], 2
    mov byte [eax+1H], 0
    mov dword [eax+6H], 0
?_1736: pop edi
    pop esi
    xor eax, eax
    pop ebp
    ret
    nop
    nop
