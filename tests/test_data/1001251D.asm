; ---- 1001251D ----
?_2091:
    cmp dword [?_5338], 65587
    jl ?_2092
    push esi
    push 1
    lea edx, [edi+31H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2092
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
