; ---- 100174EE ----
?_2658:
    mov dword [ebp-4H], ebx
    call ?_2622
    mov esi, eax
    cmp esi, ebx
    jnz ?_2659
    push 1
    push ?_5430
    push 4299
    push ?_5397
    call ?_0267
    add esp, 16
    xor eax, eax
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
