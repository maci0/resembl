; ---- 10013277 ----
?_2155:
    mov edx, dword [esp+20H]
    push edi
    push 1
    push 4
    push ?_5548
    mov dword [?_5531], edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2156
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 12
    ret
