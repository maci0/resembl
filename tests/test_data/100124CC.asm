; ---- 100124CC ----
?_2088:
    push esi
    push 1
    lea edx, [edi+5H]
    push 32
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2089
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
