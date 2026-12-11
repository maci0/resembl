; ---- 10022332 ----
?_4603:
    cmp ebp, 45
    mov eax, ebx
    jnz ?_4604
    neg eax
?_4604: pop edi
    pop esi
    pop ebp
    pop ebx
    ret
