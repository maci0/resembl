; ---- 100174D0 ----
?_2657:
    push ebp
    mov ebp, esp
    sub esp, 1040
    mov eax, dword [?_5668]
    push ebx
    xor ebx, ebx
    push esi
    cmp eax, ebx
    jnz ?_2658
    pop esi
    xor eax, eax
    pop ebx
    mov esp, ebp
    pop ebp
    ret
