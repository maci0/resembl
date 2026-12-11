; ---- 100218CA ----
?_4479:
    push ebp
    mov ebp, esp
    sub esp, 12
    xor eax, eax
    push eax
    push eax
    push eax
    push eax
    push dword [ebp+0CH]
    lea eax, [ebp+0CH]
    push eax
    lea eax, [ebp-0CH]
    push eax
    call ?_4626
    push dword [ebp+8H]
    lea eax, [ebp-0CH]
    push eax
    call ?_4477
    add esp, 36
    leave
    ret
